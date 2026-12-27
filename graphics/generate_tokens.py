"""Compile the shared JSON design tokens to CSS and a visual palette."""
import json
import argparse
from pathlib import Path
from xml.sax.saxutils import escape

HERE=Path(__file__).resolve().parent
def css(theme):
    lines=["/* Generated from theme.json; do not edit directly. */",":root {"]
    lines += [f"  --ta-{k.replace('_','-')}: {v};" for k,v in theme["colors"].items()]
    lines += [f"  --ta-font: {theme['font']}, system-ui, sans-serif;",
              f"  --ta-line-width: {theme['line_width']}px;", "}"]
    return "\n".join(lines)+"\n"

def palette(theme):
    keys=["red","ink","gold","cream","slate","grid","blue","green","burgundy","purple"]
    elements=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 270" role="img" aria-labelledby="title"><title id="title">Terrapinalytics color palette</title>',
               '<rect width="1000" height="270" fill="#faf9f6"/>']
    for i,k in enumerate(keys):
        x=20+(i%5)*194;y=18+(i//5)*125;v=theme["colors"][k]
        elements += [f'<rect x="{x}" y="{y}" width="180" height="68" rx="4" fill="{v}" stroke="#dededb"/>',
                     f'<text x="{x}" y="{y+88}" font-family="Inter, sans-serif" font-size="16" font-weight="700" fill="#171c21">{escape(k.title())}</text>',
                     f'<text x="{x}" y="{y+107}" font-family="monospace" font-size="14" fill="#66717a">{v}</text>']
    return "\n".join(elements+["</svg>"])+"\n"
def main():
    p=argparse.ArgumentParser();p.add_argument("--check",action="store_true");a=p.parse_args()
    theme=json.loads((HERE/"theme.json").read_text())
    for name,content in [("theme.css",css(theme)),("palette.svg",palette(theme))]:
        target=HERE/name
        if a.check: assert target.read_text()==content, f"Regenerate {target}"
        else: target.write_text(content)
if __name__=="__main__": main()
