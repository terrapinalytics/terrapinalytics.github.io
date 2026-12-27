"""Editable data-first primitives; domain-specific semantics belong in callers."""
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch
from graphics.theme import C, percent_axis

def line(ax, xs, ys, label, color, *, marker="o", linestyle="-", **kwargs):
    return ax.plot(xs,ys,color=color,label=label,marker=marker,linestyle=linestyle,**kwargs)[0]

def reference(ax, y, label, *, color=None):
    ax.axhline(y,color=color or C["slate"],linestyle="--",lw=1.6)
    ax.text(.99,y,label,transform=ax.get_yaxis_transform(),ha="right",va="bottom",color=color or C["slate"])

def bars(ax, labels, vals, colors, *, maximum=None, percent=False):
    y=list(range(len(labels)))
    ax.barh(y,vals,color=colors,height=.48)
    ax.set_yticks(y,labels);ax.invert_yaxis()
    if maximum is not None: ax.set_xlim(0,maximum)
    if percent: percent_axis(ax,"x")
    for i,val in enumerate(vals):
        ax.annotate(f"{val:.1%}" if percent else f"{val:g}",(val,i),xytext=(6,0),textcoords="offset points",va="center",weight="bold")

def scatter(ax, xs, ys, *, color=None, **kwargs):
    return ax.scatter(xs,ys,color=color or C["red"],edgecolors=C["cream"],linewidth=.7,**kwargs)

def node(ax,x,y,w,h,text,*,fill=None,edge=None,color=None,size=11,weight="normal"):
    patch=FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle="round,pad=0.008,rounding_size=.012",fc=fill or C["white"],ec=edge or C["grid"],lw=1.2)
    ax.add_patch(patch);ax.text(x,y,text,ha="center",va="center",fontsize=size,color=color or C["ink"],weight=weight,linespacing=1.15)

def arrow(ax,x1,y1,x2,y2,*,color=None):
    ax.annotate("",xy=(x2,y2),xytext=(x1,y1),arrowprops={"arrowstyle":"-|>","color":color or C["slate"],"lw":1.35,"shrinkA":2,"shrinkB":2})
