"""Regenerate the 2PA article figures directly from the repository event logs.
Run from repo root: python -m graphics.examples.down14.generate --format all
"""
from pathlib import Path
import argparse, csv, collections, json, math
from datetime import date
import numpy as np
from graphics.theme import C, FORMATS, FONT, canvas, export, percent_axis
from graphics.templates.charts import line, reference, node, arrow

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "assets/articles"
DEFAULT_OUT = Path(__file__).with_name("figures")
def rows(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(data=DATA):
    nfl=[r for r in rows(data/"nfl_down14_events.csv") if r["included_in_regular_season_attempt_rate"]=="yes"]
    fbs=[r for r in rows(data/"fbs_down14_events.csv") if r["main_sample"]=="True"]
    summary=rows(data/"down14_season_summary.csv")
    # Reconcile every season, including attempts and conversions, against the existing summary.
    for s in summary:
        rs=[r for r in (nfl if s["level"]=="NFL" else fbs) if r["season"]==s["season"]]
        assert len(rs)==int(s["qualifying_touchdowns"]), ("opportunities",s)
        assert sum(r["attempt"]=="2PT" for r in rs)==int(s["two_point_attempts"]), ("attempts",s)
        assert sum(r["attempt"]=="2PT" and r["result"]=="success" for r in rs)==int(s["two_point_successes"]), ("conversions",s)
        assert sum(r["attempt"]=="PAT" for r in rs)==int(s["pat_attempts"]), ("PAT",s)
    return nfl,fbs,summary
def win(p):
    return p + (1-p)*p*.5

def decision_tree(fmt,out):
    f,ax=canvas("Why going for two early opens another path to win",
      "Two unanswered touchdowns · automatic PATs · 50% two-point and overtime win probabilities",
      "Source: Terrapinalytics probability model",format=fmt,
      footnote="All terminal percentages are unconditional within the two-TD scenario. No further opponent scoring.")
    ax.set_position([.05,.16,.90,ax.get_position().y1-.16]);ax.set(xlim=(0,1),ylim=(0,1));ax.axis("off")
    small=fmt=="social";sz=9.5 if small else 10.5
    # Two strategy columns, split early-2 column. Explicit terminal losses.
    node(ax,.50,.92,.37,.10,"FIRST TD  |  DOWN 8",fill=C["ink"],edge=C["ink"],color=C["white"],size=sz,weight="bold")
    node(ax,.20,.74,.32,.11,"Kick PAT\nDown 7",size=sz,weight="bold")
    node(ax,.69,.74,.54,.11,"Go for two",fill=C["red"],edge=C["red"],color=C["white"],size=sz,weight="bold")
    arrow(ax,.43,.865,.20,.80);arrow(ax,.58,.865,.69,.80)
    for x,t in [( .20,"Second TD + PAT\nTie → overtime"),(.50,"50% make\nDown 6"),(.84,"50% miss\nDown 8")]:
        node(ax,x,.55,.27 if x!=.2 else .29,.13,t,size=sz)
    arrow(ax,.20,.68,.20,.62);arrow(ax,.63,.68,.50,.62);arrow(ax,.75,.68,.84,.62)
    node(ax,.20,.32,.32,.19,"50% win\n50% loss",fill=C["white"],size=sz,weight="bold")
    node(ax,.50,.32,.26,.19,"Second TD + PAT\n50% win",fill=C["positive_fill"],edge=C["green"],size=sz,weight="bold")
    node(ax,.84,.32,.28,.19,"Second TD + 2PA\n12.5% OT win\n12.5% OT loss\n25% miss / loss",fill=C["white"],size=sz)
    for x in [.20,.50,.84]:arrow(ax,x,.48,x,.42)
    node(ax,.20,.095,.32,.13,"PAT FIRST\n50% WIN",fill=C["ink"],edge=C["ink"],color=C["white"],size=sz+2,weight="bold")
    node(ax,.69,.095,.57,.13,"2PA FIRST\n62.5% WIN",fill=C["red"],edge=C["red"],color=C["white"],size=sz+2,weight="bold")
    export(f,out,"01_decision_tree")

def break_even(fmt,out,fbs):
    attempts=[r for r in fbs if r["attempt"]=="2PT"]
    situ=sum(r["result"]=="success" for r in attempts)/len(attempts)
    f,ax=canvas("A 38.2% conversion rate is enough",
      "Win probability conditional on two unanswered touchdowns; automatic PATs and even overtime odds",
      "Source: model + FBS down-14 event log",format=fmt,
      footnote=f"FBS situational sample: {len(attempts)} tries, partial 2026. Not a league-wide estimate or actual game win rate.")
    p=np.linspace(0,1,401);y=win(p);threshold=(3-math.sqrt(5))/2
    ax.fill_between(p,y,.5,where=p>=threshold,color=C["green"],alpha=.10)
    ax.fill_between(p,y,.5,where=p<threshold,color=C["burgundy"],alpha=.08)
    ax.plot(p,y,color=C["red"],lw=2.8,label="2PA first")
    reference(ax,.5,"PAT first: 50%",color=C["ink"])
    ax.axvline(threshold,ls=":",color=C["slate"]);ax.scatter(threshold,.5,color=C["ink"],zorder=5)
    ax.annotate("38.2%\nbreak-even",(threshold,.5),(.15,.68),arrowprops={"arrowstyle":"->","color":C["slate"]},weight="bold",fontsize=10)
    ax.scatter(situ,win(situ),color=C["red"],zorder=5)
    ax.annotate(f"{situ:.1%} FBS sample\n{win(situ):.1%} modeled win",(situ,win(situ)),(.055,.34),arrowprops={"arrowstyle":"-","color":C["slate"]},fontsize=10)
    ax.scatter(.5,win(.5),color=C["red"],zorder=5)
    ax.annotate("50% conversion\n62.5% win",(.5,win(.5)),(.62,.68),arrowprops={"arrowstyle":"-","color":C["slate"]},fontsize=10)
    ax.set(xlim=(0,1),ylim=(0,1),xlabel="Probability of converting a two-point attempt",ylabel="Conditional win probability")
    percent_axis(ax,"x",.2);percent_axis(ax,"y",.2)
    ax.text(.78,.96,"2PA first",color=C["red"],ha="center",weight="bold")
    export(f,out,"02_break_even")

def adoption(fmt,out,summary,nfl,fbs):
    nfl_last=max(r["date"] for r in nfl);fbs_last=max(r["date"] for r in fbs)
    f,ax=canvas("NFL teams go for two more often than FBS teams",
      "Share of fourth-quarter touchdowns scored down 14 followed by a two-point try",
      "Source: Terrapinalytics down-14 event logs",format=fmt,
      footnote=f"2026 partial; latest included NFL event {nfl_last}, FBS {fbs_last}. These dates do not prove full coverage.")
    for level,col,label in [("NFL",C["red"],"NFL"),("FBS_vs_FBS",C["ink"],"FBS")]:
        rs=sorted([s for s in summary if s["level"]==level],key=lambda x:int(x["season"]))
        x=np.array([int(s["season"]) for s in rs]);n=np.array([int(s["two_point_attempts"]) for s in rs]);d=np.array([int(s["qualifying_touchdowns"]) for s in rs]);y=n/d
        line(ax,x[:-1],y[:-1],label,col)
        ax.plot(x[-2:],y[-2:],color=col,ls="--",lw=1.8);ax.scatter(x[-1],y[-1],edgecolor=col,facecolor=C["cream"],linewidth=2,zorder=5)
        for xx,yy,nn,dd in zip(x,y,n,d):
            offset=9 if level=="NFL" or yy<.055 else -13
            ax.annotate(f"{nn}/{dd}",(xx,yy),xytext=(0,offset),textcoords="offset points",ha="center",color=col,fontsize=9.5,weight="bold")
        ax.text(x[-1]+.13,y[-1],label,color=col,weight="bold",va="center")
    ax.set(xlim=(2020.75,2026.6),ylim=(0,.69),xticks=range(2021,2027),xticklabels=["2021","2022","2023","2024","2025","2026*"],ylabel="Share of qualifying touchdowns")
    percent_axis(ax,"y",.1);ax.grid(axis="x",visible=False)
    export(f,out,"03_adoption")

def outcomes(fmt,out,fbs):
    attempts=[r for r in fbs if r["attempt"]=="2PT"]
    f,ax=canvas("What happened after the first two-point try?",
      f"FBS: all {len(attempts)} qualifying attempts in the existing event log, 2021–2026 partial",
      "Source: Terrapinalytics FBS down-14 event log",format=fmt,
      footnote="Next touchdown can include overtime. Descriptive results from a selected sample; not evidence of causation.")
    ax.set_position([.05,.16,.90,ax.get_position().y1-.16]);ax.axis("off");ax.set(xlim=(0,1),ylim=(0,1))
    for x,t in [( .14,"FIRST TRY"),(.49,"NEXT TOUCHDOWN"),(.83,"GAME RESULT")]:
        ax.text(x,.97,t,ha="center",va="top",weight="bold",size=10,color=C["slate"])
    sz=10 if fmt=="social" else 11
    for center,res,col,label in [(.73,"success",C["green"],"Converted"),(.29,"failure",C["burgundy"],"Failed")]:
        rs=[r for r in attempts if r["result"]==res]
        node(ax,.14,center,.24,.22,f"{label}\n{len(rs)}",edge=col,color=col,size=sz+1,weight="bold")
        for yy,flag,lab in [(center+.105,"True","Same team"),(center-.105,"False","Other / none")]:
            branch=[r for r in rs if r["next_td_same_team"]==flag]
            wins=sum(r["won"]=="True" for r in branch);loss=len(branch)-wins
            node(ax,.49,yy,.26,.15,f"{lab}\n{len(branch)} of {len(rs)}",size=sz)
            node(ax,.83,yy,.26,.15,f"{wins} {'win' if wins==1 else 'wins'}  ·  {loss} {'loss' if loss==1 else 'losses'}",size=sz,fill=C["positive_fill"] if wins else C["negative_fill"])
            arrow(ax,.27,center,.35,yy);arrow(ax,.63,yy,.69,yy)
    export(f,out,"04_outcomes")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--format", choices=[*FORMATS,"all"],default="article")
    parser.add_argument("--out",type=Path,default=DEFAULT_OUT)
    parser.add_argument("--data",type=Path,default=DATA)
    args=parser.parse_args()
    nfl,fbs,summary=load_data(args.data)
    assert abs(win((3-math.sqrt(5))/2)-.5)<1e-10 and win(.5)==.625
    for fmt in FORMATS if args.format=="all" else [args.format]:
        dest=args.out/fmt
        decision_tree(fmt,dest);break_even(fmt,dest,fbs);adoption(fmt,dest,summary,nfl,fbs);outcomes(fmt,dest,fbs)
    print(f"Rendered with {FONT}; event logs reconciled: NFL {len(nfl)}, FBS {len(fbs)}")
if __name__=="__main__": main()
