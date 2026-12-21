# Coaching model replay (private data, public code)
The December 20, 2026 KPOE/pKP and national SRS CSOE pilots are exploratory.
This runner reproduces the forecast stage from precomputed private features;
it does not rebuild season/coach identity panels or collect ratings. No raw
ratings, candidate screens, validation observations or private model exports
are checked into the public repository or uploaded as Actions artifacts.

Run in Python 3.12 using the pinned requirements:

```sh
python -m pip install -r scripts/coach-models/requirements.txt
python scripts/coach-models/replay.py \
  --kp-history /private/historical_panel.csv \
  --kp-current /private/current_screen.csv \
  --cs-transitions /private/historical_transitions.csv \
  --cs-validation /private/point_forecast_validation.csv \
  --cs-current /private/current_rankings.csv \
  --completed-season 2026 --out /private/replay-new-version
```

Supply current features generated as of the declared completed season, not
partial current-season or future data. KPOE's current-screen base determines
the destination by default; `--destination-baseline` takes a different
prehire adjusted-margin baseline. The additional delta field is predicted
destination KP minus source cKP (not the difference between job baselines).

pKP keeps the original bounded ridge fit, n/(n+3) shrinkage, and expanding
rolling-origin validation with three full seasons finished before the test
hire and a minimum 20 training rows. It compares the same test hires against
CSOE feature and baseline alternatives. CSOE retains the earlier national SRS
candidate-sensitive sensitivity, not the later preferred context-only
predictor. Its predictive errors come from the original separately-generated
prequential residual panel; this runner does not regenerate those residuals.
Both methods inherit coverage, source-proxy, selection, and opportunity biases.
The predictive targets are fixed-horizon program performance, not incumbent
survival. They are not probabilities of being hired.

Outputs go to a new directory outside this repository. Manifest hashes cover
all five input snapshots, model code, output CSVs, settings and dependency
versions. Compare manifests to detect changes; never claim a refresh when
only stale snapshots were replayed. Missing inputs fail the run. Do not
publish real artifacts unless source rights and review explicitly permit it.
Public GitHub Actions runs synthetic-only regression checks on model code
changes (or manually), not private forecasts. Use the existing research
review to check for updated private inputs and replay them in the private
workspace. No new scheduled GitHub Actions runs or network requests are needed.
