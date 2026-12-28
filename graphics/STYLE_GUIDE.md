# Terrapinalytics graphics style guide · v1.0
**Status:** draft for editorial review. The live site is unchanged.

Charts should read like editorial journalism, not dashboard screenshots. Use the existing [website identity](../assets/site.css) and make the main finding immediately apparent. Make every published graphic readable independently of its article. Build a source-controlled chart from data, never redraw numerical charts with generative imagery.

## Visual identity

![Brand and analytical colors](palette.svg)

| Token | Hex | Use |
|---|---|---|
| Red | #C8102E | Maryland and focal series/strategy |
| Ink | #171C21 | Primary text, neutral contrast series |
| Gold | #E3AC19 | Accent, benchmark highlight; never small text on cream |
| Cream | #FAF9F6 | Figure background |
| Slate | #66717A | Axis labels, sources, secondary text |
| Grid | #DEDEDB | Gridlines and borders, not data text |
| Blue | #286B91 | Additional comparison series |
| Green | #19765D | Positive outcomes if appropriate |
| Burgundy | #A23B3B | Negative outcomes if appropriate |
| Purple | #76569C | Additional categories |

The first six colors are taken from the existing site CSS; the analytical extensions are proposed for review. Do not equate Maryland red with negative outcomes. Use gray or ink/dashed comparison lines for benchmarks. In team comparisons, Maryland remains red; use actual team colors selectively, with distinct marker shapes, labels, or line styles. A color alone must never communicate an important distinction. The red, ink, slate, blue, green, burgundy and purple tokens were checked against cream for at least 4.5:1 contrast; gold and grid are intentionally decorative.

- **Typeface:** Inter, bold headline, regular labels and notes. DejaVu Sans fallback if Inter unavailable. SVG retains editable text; use PNG for exact cross-platform typography. Install Inter before generating publication exports.
- **Hierarchy:** finding as headline; subtitle supplies metric and population. Direct labels over legends. Light gridlines, no 3D effects, restrained accent colors. Source and necessary qualifications in footer. Use the split-color italic wordmark.
- **Scale:** bars begin at zero. Axis units visible; avoid misleading truncation. Annotate denominator/sample sizes, uncertainty where applicable, and missing/partial coverage. No causal implication from descriptive subgroups.
- **Accessibility:** alt text or adjoining equivalent summary/table on website; test at narrow mobile widths. Avoid text on curves and labels over marks. Provide shapes/line styles in addition to color.
- **Formatting:** article 1200×800; social 1080×1080; wide 1600×900. Re-layout rather than crop. SVG is primary for Quarto; PNG is the preview/social export. Keep source data, code, and assumptions linked in the article.

## Diagram construction rules

Use a uniform grid for decision trees and outcome flows. Every box within a row must have the same height and every column the same width. Multi-column boxes span the grid precisely, including its gutters. Route connectors orthogonally from the actual box edges; shared forks use a single horizontal or vertical bus. Never place boxes by ad hoc coordinates or use diagonal connectors crossing other branches. Use the shared `FlowGrid` primitive and validate text fit, region bounds and box non-overlap during generation. For comparative diagrams, align the summary boxes with their entire strategy group.

## Chart library pilot: Down 14

The figures are generated from checked-in event logs and explicit model assumptions. They are not published on the live site. The 2026 rows in these logs stop during the season, and coverage is not independently confirmed.

### Decision trees: show the entire path
![Decision tree comparing 50% kick-first and 62.5% two-point-first conditional win probabilities](examples/down14/figures/article/01_decision_tree.svg)

### Threshold curves: label the decision boundary
![Break-even curve showing the simplified model favors going for two above 38.2% conversion](examples/down14/figures/article/02_break_even.svg)

### Trend charts: label series, counts and incomplete data
![NFL versus FBS adoption rates from event logs, with 2026 partial](examples/down14/figures/article/03_adoption.svg)

### Outcomes: account for every observation
![Counts for all 41 FBS attempts, split by first try result, next touchdown, and final outcome](examples/down14/figures/article/04_outcomes.svg)

## Reproducible workflow

From the repository root, in Python 3.11 or 3.12 (install Inter for preferred typography):

```bash
python -m pip install -r graphics/requirements.txt
python -m graphics.generate_tokens
python -m graphics.examples.down14.generate --format all
python -m graphics.test_graphics
```

- `theme.json` is the only token source. `generate_tokens.py` compiles CSS and palette SVG; `theme.py` reads the same tokens for Matplotlib.
- Reuse `templates/charts.py` for line, bar, scatter, reference-line, node, arrow and checked flow-grid primitives. Additional map and interactive chart templates will be developed when needed.
- Article code should read the canonical repository data, validate filters and counts, include dataset period/cutoff, and save to its own figure directory. Never manually edit generated SVG/PNG.
- The pilot reads `assets/articles/{down14_season_summary,fbs_down14_events,nfl_down14_events}.csv`; checks season-level attempt and conversion totals before rendering. Source URLs remain in the event logs.
- `--format all` exports article, square and wide figures as SVG and PNG. For local output outside the project use `--out /path`. The article SVGs are committed as review previews; other layouts are built on demand rather than checked in.
- The graphics CI runs for relevant pull requests or by manual dispatch, validates data and outputs, and uploads 24 pilot images as artifacts. It never publishes the site or fetches external sports data.
- Google Docs is the editorial review surface; keep original suggestions until the editor approves the new previews. After approval, use SVGs in Quarto and PNGs in Docs, with alt text and the canonical code/data link.

## Review checklist

- [ ] Headline and calculations agree with source data and stated assumptions.
- [ ] Data source, population, units, cutoff and sample sizes are clear.
- [ ] Missing data are not treated as zero, and observations are not presented as causal effects.
- [ ] Mobile and wide layouts are legible; no clipping or obscured labels.
- [ ] Color contrasts, marker/line styles and direct labels support accessibility.
- [ ] The figure regenerates from source; data updates require no manual image edits.
- [ ] Editor has approved the chart before publication.
