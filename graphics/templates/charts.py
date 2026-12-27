"""Editable data-first primitives; domain-specific semantics belong in callers."""
from dataclasses import dataclass
from itertools import combinations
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
    patch=FancyBboxPatch((x-w/2,y-h/2),w,h,boxstyle="round,pad=0,rounding_size=.012",fc=fill or C["white"],ec=edge or C["grid"],lw=1.2)
    ax.add_patch(patch);label=ax.text(x,y,text,ha="center",va="center",fontsize=size,color=color or C["ink"],weight=weight,linespacing=1.15)
    return patch,label

def arrow(ax,x1,y1,x2,y2,*,color=None):
    ax.annotate("",xy=(x2,y2),xytext=(x1,y1),arrowprops={"arrowstyle":"-|>","color":color or C["slate"],"lw":1.35,"shrinkA":2,"shrinkB":2})

@dataclass(frozen=True)
class Box:
    """Exact edges in a shared diagram coordinate system."""
    left: float
    bottom: float
    width: float
    height: float

    @property
    def right(self): return self.left+self.width
    @property
    def top(self): return self.bottom+self.height
    @property
    def x(self): return self.left+self.width/2
    @property
    def y(self): return self.bottom+self.height/2


class FlowGrid:
    """A reusable uniform column grid with exact spans, orthogonal connectors and fit checks."""
    def __init__(self, ax, columns=3, *, margin=.015, gap=.035):
        self.ax=ax
        self.margin=margin
        self.gap=gap
        self.columns=columns
        self.width=(1-2*margin-(columns-1)*gap)/columns
        self.boxes=[]

    def cell(self,column,bottom,height,span=1):
        if column<0 or span<1 or column+span>self.columns:
            raise ValueError("Invalid grid span")
        return Box(self.margin+column*(self.width+self.gap),bottom,
                   span*self.width+(span-1)*self.gap,height)

    def draw(self,box,text,**style):
        patch,label=node(self.ax,box.x,box.y,box.width,box.height,text,**style)
        self.boxes.append((box,patch,label))
        return box

    def down(self,start,end):
        """Single vertical arrow; reject accidental off-center connections."""
        if abs(start.x-end.x)>1e-8:
            raise ValueError("Vertical link requires identical column centers")
        arrow(self.ax,start.x,start.bottom,end.x,end.top)

    def fork_down(self,start,children):
        """Bus-shaped connector with consistent 90-degree turns and vertical arrowheads."""
        top=children[0].top
        assert all(abs(c.top-top)<1e-8 for c in children)
        mid=(start.bottom+top)/2
        lo=min([start.x]+[c.x for c in children])
        hi=max([start.x]+[c.x for c in children])
        self.ax.plot([start.x,start.x],[start.bottom,mid],color=C["slate"],lw=1.35,zorder=1)
        self.ax.plot([lo,hi],[mid,mid],color=C["slate"],lw=1.35,zorder=1)
        for c in children: arrow(self.ax,c.x,mid,c.x,c.top)

    def right(self,start,end):
        if abs(start.y-end.y)>1e-8:
            raise ValueError("Horizontal link requires identical row centers")
        arrow(self.ax,start.right,start.y,end.left,end.y)

    def fork_right(self,start,children):
        left=children[0].left
        assert all(abs(c.left-left)<1e-8 for c in children)
        mid=(start.right+left)/2
        lo=min([start.y]+[c.y for c in children])
        hi=max([start.y]+[c.y for c in children])
        self.ax.plot([start.right,mid],[start.y,start.y],color=C["slate"],lw=1.35,zorder=1)
        self.ax.plot([mid,mid],[lo,hi],color=C["slate"],lw=1.35,zorder=1)
        for c in children: arrow(self.ax,mid,c.y,c.left,c.y)

    def validate(self):
        """Fail the build for overlapping boxes, out-of-bounds nodes or overflowing labels."""
        self.ax.figure.canvas.draw()
        renderer=self.ax.figure.canvas.get_renderer()
        for box,patch,label in self.boxes:
            assert box.left>=0 and box.right<=1+1e-8 and box.bottom>=0 and box.top<=1+1e-8,box
            bb=patch.get_window_extent(renderer)
            txt=label.get_window_extent(renderer)
            # Keep a small inset rather than just testing gross clipping.
            assert txt.x0>=bb.x0+3 and txt.x1<=bb.x1-3 and txt.y0>=bb.y0+3 and txt.y1<=bb.y1-3,(label.get_text(),bb,txt)
        for (a,_,_),(b,_,_) in combinations(self.boxes,2):
            assert min(a.right,b.right)-max(a.left,b.left)<=1e-8 or min(a.top,b.top)-max(a.bottom,b.bottom)<=1e-8,(a,b)
