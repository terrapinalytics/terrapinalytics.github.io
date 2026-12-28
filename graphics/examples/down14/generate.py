"""Regenerate the 2PA article figures directly from the repository event logs.
Run from repo root: python -m graphics.examples.down14.generate --format all
"""
from pathlib import Path
import argparse, csv, collections, json, math
from datetime import date
import numpy as np
from graphics.theme import C, FORMATS, FONT, canvas, export, percent_axis
from graphics.templates.charts import line, reference, FlowGrid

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
    f,ax=canvas("Go for two early: 62.5% vs. 50%",
      "Two unanswered TDs · PAT 100% · 2PA 50% · OT win 50%",
      "Source: Terrapinalytics probability model",format=fmt,
      footnote="Terminal percentages are conditional on scoring both touchdowns with no further opponent scoring.")
    ax.set_position([.05,.15,.90,ax.get_position().y1-.15]);ax.set(xlim=(0,1),ylim=(0,1));ax.axis("off")
    sz=11 if fmt!="wide" else 11.5
    grid=FlowGrid(ax,gap=.035)
    # Each row has its own fixed height; every strategy edge is aligned to
    # its underlying grid column(s). Connectors start/end at exact edges.
    root=grid.cell(1,.88,.10)
    pat,two=grid.cell(0,.68,.115),grid.cell(1,.68,.115,span=2)
    a,b,c=[grid.cell(i,.47,.125) for i in range(3)]
    d,e,g=[grid.cell(i,.20,.185) for i in range(3)]
    pat_total,two_total=grid.cell(0,.025,.125),grid.cell(1,.025,.125,span=2)
    grid.fork_down(root,[pat,two])
    grid.down(pat,a);grid.fork_down(two,[b,c])
    for start,end in [(a,d),(b,e),(c,g)]:grid.down(start,end)
    grid.draw(root,"FIRST TD\nDOWN 8",fill=C["ink"],edge=C["ink"],color=C["white"],size=sz,weight="bold")
    grid.draw(pat,"KICK PAT\nDown 7",size=sz,weight="bold")
    grid.draw(two,"GO FOR TWO",edge=C["red"],color=C["red"],size=sz+1,weight="bold")
    grid.draw(a,"Second TD + PAT\nTie → overtime",size=sz)
    grid.draw(b,"50% convert\nDown 6",size=sz)
    grid.draw(c,"50% miss\nDown 8",size=sz)
    grid.draw(d,"50% win\n50% loss",size=sz,weight="bold")
    grid.draw(e,"Second TD + PAT\n50% win",fill=C["positive_fill"],edge=C["green"],size=sz,weight="bold")
    grid.draw(g,"Second TD + 2PA\n12.5% OT win\n12.5% OT loss\n25% miss / loss",size=sz-0.5)
    grid.draw(pat_total,"PAT FIRST\n50% WIN",fill=C["ink"],edge=C["ink"],color=C["white"],size=sz+2,weight="bold")
    grid.draw(two_total,"2PA FIRST\n62.5% WIN",fill=C["red"],edge=C["red"],color=C["white"],size=sz+2,weight="bold")
    grid.validate()
    export(f,out,"01_decision_tree")

def break_even(fmt,out,fbs):
    attempts=[r for r in fbs if r["attempt"]=="2PT"]
    situ=sum(r["result"]=="success" for r in attempts)/len(attempts)
    f,ax=canvas("The break-even conversion rate is 38.2%",
      "Two unanswered TDs · automatic PATs · 50% chance to win overtime",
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
        marker="o" if level=="NFL" else "s"
        line(ax,x[:-1],y[:-1],label,col,marker=marker)
        ax.plot(x[-2:],y[-2:],color=col,ls="--",lw=1.8);ax.scatter(x[-1],y[-1],marker=marker,edgecolor=col,facecolor=C["cream"],linewidth=2,zorder=5)
        for xx,yy,nn,dd in zip(x,y,n,d):
            offset=9 if level=="NFL" or yy<.055 else -13
            ax.annotate(f"{nn}/{dd}",(xx,yy),xytext=(0,offset),textcoords="offset points",ha="center",color=col,fontsize=9.5,weight="bold")
        ax.text(x[-1]+.12,y[-1],f"{label} {y[-1]:.0%}",color=col,weight="bold",va="center",fontsize=10)
    ax.set(xlim=(2020.75,2027.0),ylim=(0,.69),xticks=range(2021,2027),xticklabels=["2021","2022","2023","2024","2025","2026*"],ylabel="Share of qualifying touchdowns")
    percent_axis(ax,"y",.1);ax.grid(axis="x",visible=False)
    export(f,out,"03_adoption")

def outcomes(fmt,out,fbs):
    attempts=[r for r in fbs if r["attempt"]=="2PT"]
    f,ax=canvas("What happened after the first two-point try?",
      f"FBS: all {len(attempts)} qualifying attempts in the existing event log, 2021–2026 partial",
      "Source: Terrapinalytics FBS down-14 event log",format=fmt,
      footnote="Next touchdown can include overtime. Descriptive results from a selected sample; not evidence of causation.")
    ax.set_position([.05,.16,.90,ax.get_position().y1-.16]);ax.axis("off");ax.set(xlim=(0,1),ylim=(0,1))
    grid=FlowGrid(ax,gap=.060)
    for i,t in enumerate(["FIRST TRY","NEXT TOUCHDOWN","GAME RESULT"]):
        ax.text(grid.cell(i,0,.1).x,.97,t,ha="center",va="top",weight="bold",size=10,color=C["slate"])
    sz=11 if fmt!="wide" else 11.5
    for center,res,col,label in [(.72,"success",C["green"],"Converted"),(.28,"failure",C["burgundy"],"Failed")]:
        rs=[r for r in attempts if r["result"]==res]
        first=grid.cell(0,center-.11,.22)
        next_boxes=[grid.cell(1,center+offset-.08,.16) for offset in (.10,-.10)]
        ends=[grid.cell(2,n.bottom,n.height) for n in next_boxes]
        grid.fork_right(first,next_boxes)
        for n,end in zip(next_boxes,ends):grid.right(n,end)
        grid.draw(first,f"{label}\n{len(rs)}",edge=col,color=col,size=sz+1,weight="bold")
        for n,end,flag,lab in zip(next_boxes,ends,("True","False"),("Same team","Other / none")):
            branch=[r for r in rs if r["next_td_same_team"]==flag]
            wins=sum(r["won"]=="True" for r in branch);loss=len(branch)-wins
            grid.draw(n,f"{lab}\n{len(branch)} of {len(rs)}",size=sz)
            grid.draw(end,f"{wins} {'win' if wins==1 else 'wins'} · {loss} {'loss' if loss==1 else 'losses'}",size=sz,fill=C["positive_fill"] if wins else C["negative_fill"])
    grid.validate()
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
