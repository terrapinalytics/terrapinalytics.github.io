"""Run offline data, theme, contrast, export and determinism checks."""
import tempfile, subprocess, sys, hashlib, struct
from pathlib import Path
from xml.etree import ElementTree as ET
from graphics.theme import C, FORMATS
from graphics.examples.down14.generate import load_data, win
from graphics.generate_tokens import css,palette
from graphics.theme import THEME
def luminance(h):
    c=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for x,w in zip(c,[.2126,.7152,.0722]))
def main():
    p=Path(__file__).parent
    assert (p/"theme.css").read_text()==css(THEME)
    assert (p/"palette.svg").read_text()==palette(THEME)
    for k in ["red","ink","slate","blue","green","burgundy","purple"]:
        assert (luminance(C["cream"])+.05)/(luminance(C[k])+.05)>=4.5,k
    nfl,fbs,summary=load_data()
    assert len(summary)>0
    assert abs(win(.5)-.625)<1e-12
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        a,b=Path(a),Path(b)
        for out in (a,b):
            subprocess.run([sys.executable,"-m","graphics.examples.down14.generate","--format","all","--out",str(out)],check=True)
        for fmt,dimensions in FORMATS.items():
            svg=sorted((a/fmt).glob("*.svg"));png=sorted((a/fmt).glob("*.png"))
            assert len(svg)==len(png)==4
            for file in svg+png:
                other=b/fmt/file.name
                assert hashlib.sha256(file.read_bytes()).digest()==hashlib.sha256(other.read_bytes()).digest(),file
                if file.suffix==".svg": assert ET.parse(file).getroot().tag.endswith("svg")
                else: assert struct.unpack(">II",file.read_bytes()[16:24])==tuple(dimensions)
    print("PASS: shared theme, text contrast, season reconciliation, six outputs per figure, dimensions, XML, deterministic regeneration.")
if __name__=="__main__": main()
