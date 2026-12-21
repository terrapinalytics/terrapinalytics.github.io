"""Replay the 2026-12-20 coaching forecast pilots from private feature snapshots.

Run outside the published site. No network, raw data acquisition, or publishing.
"""
import argparse
import hashlib
import json
from pathlib import Path
import platform

import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.integrate import cumulative_trapezoid
from scipy.optimize import lsq_linear
from scipy.stats import norm
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

VERSION = "2026-12-20-pilots-v1"
MODES = ["pKP", "CSOE", "absolute_only", "KPOE_only"]


def require_unique(d, keys):
    if d[keys].isna().any().any() or d.duplicated(keys).any():
        raise ValueError("Missing or duplicate observation keys: " + ", ".join(keys))


def require_finite(d, cols):
    if not np.isfinite(d[cols].to_numpy(dtype=float)).all():
        raise ValueError("Invalid numeric model feature(s): " + ", ".join(cols))


def kp_x(d, mode):
    rel = d.n / (d.n + 3)
    one = np.ones(len(d))
    if mode == "pKP":
        return np.c_[one, rel * d.prior_kpoe, rel * (d.prior_ckp - d.base)]
    if mode == "CSOE":
        return np.c_[one, (d.prior_csoe - 50) / 10]
    if mode == "absolute_only":
        return np.c_[one, rel * (d.prior_ckp - d.base)]
    if mode == "KPOE_only":
        return np.c_[one, rel * d.prior_kpoe]
    raise ValueError("Unknown mode")


def kp_fit(d, mode):
    x = kp_x(d, mode)
    k = x.shape[1]
    xx = np.vstack([x, np.diag([0] + [2] * (k - 1))])
    yy = np.r_[d.target - d.base, np.zeros(k)]
    if mode == "CSOE":
        return np.linalg.lstsq(xx, yy, rcond=None)[0]
    result = lsq_linear(xx, yy, bounds=([-np.inf] + [0] * (k - 1), [np.inf] + [1] * (k - 1)))
    if not result.success:
        raise RuntimeError("pKP fitting failed")
    return result.x


def kpoe(historical, current, completed, dest=None):
    require_unique(historical, ["TeamID", "hire_season"])
    require_unique(current, ["coach", "school"])
    d = historical.dropna(subset=["target", "base", "prior_kpoe", "prior_ckp", "prior_csoe"]).copy()
    d = d[d.hire_season + 2 <= completed]
    require_finite(d, ["target", "base", "prior_kpoe", "prior_ckp", "prior_csoe", "n", "hire_season"])
    if len(d) < 20 or (d.n <= 0).any():
        raise ValueError("Insufficient or invalid KPOE training data")
    pred = []
    for y, test in d.groupby("hire_season"):
        train = d[d.hire_season + 2 < y]
        if len(train) < 20:
            continue
        for mode in ["baseline", "baseline_plus_mean"] + MODES:
            p = test.base.to_numpy(dtype=float).copy()
            if mode == "baseline_plus_mean":
                p += (train.target - train.base).mean()
            elif mode in MODES:
                p += kp_x(test, mode) @ kp_fit(train, mode)
            for r, v in zip(test.itertuples(), p):
                pred.append(dict(coach=r.coach, school=r.school, hire_season=y, mode=mode,
                                 actual=r.target, pred=v, error=v - r.target, train_n=len(train)))
    if not pred:
        raise ValueError("No eligible rolling validation observations")
    v = pd.DataFrame(pred)
    summary = v.groupby("mode").error.agg(n="size", rmse=lambda x: np.sqrt(np.mean(x*x)),
                                        mae=lambda x: np.mean(abs(x)), bias="mean").reset_index()
    fits = {m: kp_fit(d, m) for m in MODES}
    coefficients = pd.DataFrame([dict(mode=m, intercept=f[0], coefficient1=f[1],
                                    coefficient2=f[2] if m == "pKP" else np.nan, train_n=len(d))
                                 for m, f in fits.items()])
    f = current.drop(columns=["pKP_Maryland"], errors="ignore").copy()
    if dest is not None:
        f["base"] = float(dest)
    ok = f[["base", "prior_kpoe", "prior_ckp", "n"]].notna().all(axis=1) & (f.n > 0)
    require_finite(f.loc[ok], ["base", "prior_kpoe", "prior_ckp", "n"])
    f["pKP"] = np.nan
    f.loc[ok, "pKP"] = f.loc[ok, "base"] + kp_x(f.loc[ok], "pKP") @ fits["pKP"]
    f["delta_from_current_cKP"] = f.pKP - f.prior_ckp
    return {"kp_coefficients": coefficients, "kp_rolling_validation": v,
            "kp_validation_summary": summary, "kp_current": f}


def cs_x(d):
    s = (d.simplified_career - 50) / 10
    gap = ((d.dest_baseline - d.origin_baseline) + (d.dest_conf - d.origin_conf)) / 2
    return np.column_stack([d.dest_baseline, s, d.origin_abs, gap, s * gap])


def csoe(transitions, residuals, current, completed):
    require_unique(current, ["TeamID"])
    require_unique(transitions, ["TeamID", "hire_season"])
    tr = transitions[transitions.target_v2_3.notna() & (transitions.hire_season + 2 <= completed)]
    e = residuals[(residuals.horizon == 3) & (residuals.hire_season + 2 <= completed)].error.to_numpy()
    if len(tr) < 20 or len(e) < 20 or not np.isfinite(e).all() or not np.isfinite(cs_x(tr)).all():
        raise ValueError("Insufficient or invalid CSOE calibration data")
    sc = StandardScaler().fit(cs_x(tr))
    mdl = Ridge(alpha=10, fit_intercept=False).fit(sc.transform(cs_x(tr)), tr.target_v2_3 - 50)
    p = current.copy()
    cols = ["raw_pred", "predicted_csoe", "p10", "p90", "prob_above50", "support_capped_prediction"]
    p[cols] = np.nan
    ok = p.simplified_career.notna()
    if not np.isfinite(cs_x(p[ok])).all():
        raise ValueError("Invalid CSOE current features")
    grid = np.linspace(0, 100, 401)
    bw = max(2, 1.06 * np.std(e, ddof=1) * len(e)**(-.2))

    def dist(pred):
        d = norm.pdf((grid[:, None]-pred-e[None, :])/bw).mean(axis=1)/bw
        area = np.trapezoid(d, grid)
        if area <= 0 or not np.isfinite(area):
            raise ValueError("CSOE probability distribution underflow")
        d /= area
        cdf = np.r_[0, cumulative_trapezoid(d, grid)]
        return [np.trapezoid(d*grid, grid), np.interp(.1, cdf, grid),
                np.interp(.9, cdf, grid), 1-np.interp(50, grid, cdf)]

    if ok.any():
        p.loc[ok, "raw_pred"] = 50 + mdl.predict(sc.transform(cs_x(p[ok])))
        for i, z in p[ok].iterrows():
            p.loc[i, cols[1:5]] = dist(z.raw_pred)
        clipped = p[ok].copy()
        clipped["simplified_career"] = clipped.simplified_career.clip(tr.simplified_career.min(), tr.simplified_career.max())
        for i, pred in zip(clipped.index, 50 + mdl.predict(sc.transform(cs_x(clipped)))):
            p.loc[i, "support_capped_prediction"] = dist(pred)[0]
    stats = pd.DataFrame([dict(training_n=len(tr), residual_n=len(e),
                               historical_rmse=np.sqrt(np.mean(e*e)), historical_mae=np.mean(abs(e)))])
    return {"cs_current": p.sort_values(["pool", "predicted_csoe"], ascending=[True, False]),
            "cs_calibration_summary": stats}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ["kp-history", "kp-current", "cs-transitions", "cs-validation", "cs-current"]:
        ap.add_argument("--" + name, required=True, type=Path)
    ap.add_argument("--completed-season", required=True, type=int)
    ap.add_argument("--destination-baseline", type=float)
    ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args()
    paths = {k: getattr(a, k) for k in ["kp_history", "kp_current", "cs_transitions", "cs_validation", "cs_current"]}
    out = a.out.resolve()
    # Never write to the Pages repository (including GitHub checkout paths).
    repo = Path(__file__).resolve().parents[2]
    if out == repo or repo in out.parents:
        ap.error("Output must be outside the repository")
    if out.exists():
        ap.error("Use a new output directory for an immutable replay")
    data = {k: pd.read_csv(v) for k, v in paths.items()}
    result = kpoe(data["kp_history"], data["kp_current"], a.completed_season, a.destination_baseline)
    result.update(csoe(data["cs_transitions"], data["cs_validation"], data["cs_current"], a.completed_season))
    out.mkdir(parents=True)
    for name, frame in result.items():
        frame.to_csv(out / (name + ".csv"), index=False)
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    manifest = dict(model_version=VERSION, code_sha256=digest(Path(__file__)), completed_season=a.completed_season,
                    destination_baseline_override=a.destination_baseline,
                    inputs={k: {"sha256": digest(v), "rows": len(data[k])} for k, v in paths.items()},
                    outputs={p.name: digest(p) for p in sorted(out.glob("*.csv"))},
                    versions=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__,
                                  scipy=scipy.__version__, sklearn=sklearn.__version__))
    (out / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
