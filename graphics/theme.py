"""Shared Terrapinalytics publication theme. No network access or global data."""
from pathlib import Path
import json
import textwrap
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.offsetbox import AnchoredOffsetbox, TextArea, HPacker
from matplotlib.patches import Rectangle
from matplotlib.ticker import PercentFormatter

THEME = json.loads(Path(__file__).with_name("theme.json").read_text())
C = THEME["colors"]
FORMATS = THEME["formats"]
TYPE = THEME["typography"]

def install_theme():
    available = {f.name for f in font_manager.fontManager.ttflist}
    font = THEME["font"] if THEME["font"] in available else THEME["fallback_font"]
    plt.rcParams.update({
        "font.family": font, "font.size": TYPE["label"],
        "figure.facecolor": C["cream"], "axes.facecolor": C["cream"],
        "savefig.facecolor": C["cream"], "text.color": C["ink"],
        "axes.labelcolor": C["ink"], "axes.edgecolor": C["grid"],
        "xtick.color": C["slate"], "ytick.color": C["slate"],
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.spines.bottom": False,
        "axes.axisbelow": True, "axes.grid": True, "grid.color": C["grid"],
        "grid.linewidth": 0.7, "svg.fonttype": "none", "svg.hashsalt": "terrapinalytics-v1",
        "axes.titlesize": TYPE["headline"], "lines.linewidth": THEME["line_width"]
    })
    return font

FONT = install_theme()

def canvas(title, subtitle, source, *, format="article", footnote="", title_chars=None):
    """Return a figure and plotting area with a shared masthead and footer."""
    w,h = FORMATS[format]
    fig = plt.figure(figsize=(w/120,h/120), dpi=120)
    wide = format == "wide"
    square = format == "social"
    chars = title_chars or (58 if wide else 48 if not square else 35)
    title = "\n".join(textwrap.wrap(title, width=chars, break_long_words=False))
    subt = "\n".join(textwrap.wrap(subtitle,width=106 if wide else 87 if not square else 70,break_long_words=False))
    fig.add_artist(Rectangle((.045,.951),.055,.005, transform=fig.transFigure,color=C["red"],clip_on=False))
    fig.text(.045,.929,title,fontsize=TYPE["headline"],weight="bold",va="top",linespacing=1.1)
    top = .929 - (title.count("\n")+1)*TYPE["headline"]/72/(h/120)*1.19 - .027
    fig.text(.045,top,subt,fontsize=TYPE["subtitle"],color=C["slate"],va="top",linespacing=1.12)
    plot_top=top-(subt.count("\n")+1)*TYPE["subtitle"]/72/(h/120)*1.22-.040
    footer = "\n".join(textwrap.wrap(footnote, width=125 if wide else 99 if not square else 78,break_long_words=False))
    if footer: fig.text(.045,.092,footer,fontsize=TYPE["source"],color=C["slate"],va="bottom",linespacing=1.15)
    fig.add_artist(plt.Line2D([.045,.955],[.071,.071],transform=fig.transFigure,color=C["grid"],lw=1))
    fig.text(.045,.041,source,fontsize=TYPE["source"],color=C["slate"],va="center")
    mark = HPacker(children=[TextArea("TERRAPIN",textprops={"color":C["ink"],"weight":"bold","style":"italic","size":10}),
                            TextArea("ALYTICS",textprops={"color":C["red"],"weight":"bold","style":"italic","size":10})],align="center",pad=0,sep=0)
    wordmark=AnchoredOffsetbox(loc="center right",child=mark,pad=0,borderpad=0,frameon=False,bbox_to_anchor=(.955,.041),bbox_transform=fig.transFigure)
    fig.add_artist(wordmark)
    ax=fig.add_axes([.10,.185,.845,plot_top-.185])
    return fig,ax

def percent_axis(ax, axis="y", step=None):
    axis_obj = ax.yaxis if axis=="y" else ax.xaxis
    axis_obj.set_major_formatter(PercentFormatter(1,decimals=0))
    if step:
        from matplotlib.ticker import MultipleLocator
        axis_obj.set_major_locator(MultipleLocator(step))

def export(fig, outdir, stem, *, png=True):
    """Deterministic SVG text, plus fixed-dimension PNG and no current timestamps."""
    outdir=Path(outdir);outdir.mkdir(parents=True,exist_ok=True)
    fig.savefig(outdir / f"{stem}.svg", metadata={"Date":None,"Creator":"Terrapinalytics"})
    if png: fig.savefig(outdir / f"{stem}.png",dpi=120,metadata={"Software":"Terrapinalytics"})
    plt.close(fig)
