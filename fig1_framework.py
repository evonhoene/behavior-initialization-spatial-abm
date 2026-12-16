"""
Figure 1. Approaches to initializing health behaviors in infectious disease ABMs,
categorized by attribute dependence (horizontal) and geographic variation (vertical).

This is a conceptual figure built from the literature review; it uses no data files.
The cell contents (example studies) are typed directly into the `cells` dictionary below.

Run from anywhere:
    python code/3_analysis/fig1_framework.py
Output (relative to the repository root):
    outputs/fig1.png  (300 dpi)  and  outputs/fig1.pdf

Requirements: Python 3, matplotlib.
"""
from pathlib import Path as FilePath

import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
from matplotlib.path import Path

names = {f.name for f in font_manager.fontManager.ttflist}
plt.rcParams["font.family"] = next(
    (f for f in ("Arial", "Helvetica", "Liberation Sans") if f in names), "DejaVu Sans")
plt.rcParams["pdf.fonttype"] = 42

# ---- Colours (ink for text, light blue for cells, orange for the two compared approaches)
# ---- Palette ----------------------------------------------------------------
INK, MUTED, AXIS = "#1f2a44", "#5b6472", "#8a94a6"
CELL = "#e5ecf6"
ACCENT, ACCENT_BG = "#c2410c", "#fdf1e7"

# ---- Content -----------------------------------------------------------------
cols = [
    ("Uniform\nassignment", "same probability or coverage\nacross agents, independent\nof other attributes"),
    ("Population-conditioned\nassignment", "probability varies by\nselected attributes"),
    ("Joint-distribution\nsynthesis", "behavior generated jointly\nwith demographics and\ngeography"),
]
rows = [  # bottom -> top
    ("Spatially\nuniform", "same prevalence\neverywhere"),
    ("Regional\nvariation", "prevalence varies by\nregion or county"),
    ("Small-area\nvariation", "prevalence varies by\ntract, school, or other\nsmall area"),
]
# Example studies in each cell. Key = (column, row): column 0-2 = uniform, conditioned,
# joint-distribution; row 0-2 = spatially uniform, regional, small-area.
cells = {  # (col, row): list of (author, detail)
    (0, 2): [("Sinclair et al. (2019)", "MMR vaccination;\nschool-level coverage")],
    (1, 2): [("Gromis & Liu (2022)", "MMR vaccine exemptions;\nschool × grade"),
             ("Thakur et al. (2022)", "MMR vaccination;\nschool × age group")],
    (0, 1): [("Chang & Tassier (2023)", "influenza vaccination;\nregion-specific coverage")],
    (1, 1): [("Jones et al. (2023)", "COVID-19 vaccination;\nage × county"),
             ("Hunter et al. (2018)", "MMR vaccination;\nage × region")],
    (0, 0): [("Rodriguez et al. (2022)", "COVID-19 vaccination"),
             ("Hinch et al. (2022)", "self-isolation"),
             ("Wood & Berry (2024)", "stay-at-home, vaccination")],
    (1, 0): [("Pandey et al. (2023)", "COVID-19 booster vaccination; age"),
             ("Koo et al. (2022)", "COVID-19 vaccination; age"),
             ("Rosenstrom et al. (2022)", "COVID-19 vaccination; age, race")],
    (2, 0): [],
}
highlighted = {(0, 0)}  # uniform assignment, spatially uniform: compared in this study

# ---- Figure ----------------------------------------------------------------
fig = plt.figure(figsize=(11, 7.6))
ax = fig.add_axes([0.2, 0.05, 0.78, 0.72])
ax.set_xlim(0, 3); ax.set_ylim(0, 3); ax.axis("off")

PAD = 0.03
LINE_AUTHOR, LINE_DETAIL, GAP = 0.095, 0.078, 0.07

def box(x0, y0, x1, y1, hl):
    ax.add_patch(FancyBboxPatch((x0 + PAD, y0 + PAD), x1 - x0 - 2 * PAD, y1 - y0 - 2 * PAD,
                                boxstyle="round,pad=0,rounding_size=0.035",
                                fc=ACCENT_BG if hl else CELL,
                                ec=ACCENT if hl else "none", lw=2 if hl else 0, zorder=1))

def studies_block(cx, cy, studies):
    h = sum(LINE_AUTHOR + LINE_DETAIL * len(d.split("\n")) for _, d in studies) + GAP * (len(studies) - 1)
    y = cy + h / 2
    for i, (auth, det) in enumerate(studies):
        if i: y -= GAP
        ax.text(cx, y, auth, ha="center", va="top", fontsize=11.5, weight="bold", color=INK, zorder=3)
        y -= LINE_AUTHOR
        ax.text(cx, y, det, ha="center", va="top", fontsize=10, color=MUTED, linespacing=1.1, zorder=3)
        y -= LINE_DETAIL * len(det.split("\n"))

for (c, r), studies in cells.items():
    box(c, r, c + 1, r + 1, (c, r) in highlighted)
    if studies:
        studies_block(c + 0.5, r + 0.5, studies)

# Joint-distribution synthesis: one box spanning regional + small-area rows
box(2, 1, 3, 3, True)
studies_block(2.5, 2.5, [("Von Hoene et al. (2025)",
                          "COVID-19 vaccine uptake\nand attitudes; joint with\ndemographics by tract")])
ax.plot([2.12, 2.88], [2.0, 2.0], color=ACCENT, lw=0.8, ls=(0, (3, 3)), alpha=0.5, zorder=2)
ax.text(2.5, 1.66, "can also be generated at\nregional scale (e.g., counties)", ha="center",
        va="center", fontsize=10, style="italic", color=ACCENT, linespacing=1.15, zorder=3)

# Connector between the two compared approaches, along the row gutter
conn = Path([(0.82, 0.97), (0.82, 1.0), (2.38, 1.0), (2.47, 1.0), (2.47, 1.09), (2.47, 1.44)],
            [Path.MOVETO, Path.LINETO, Path.LINETO, Path.CURVE3, Path.CURVE3, Path.LINETO])
ax.add_patch(FancyArrowPatch(path=conn, arrowstyle="-|>,head_length=7,head_width=4",
                             lw=1.6, ls=(0, (4, 3)), color=ACCENT, zorder=4))
ax.text(1.7, 1.0, "Approaches compared in this study", ha="center", va="center",
        fontsize=10.5, weight="bold", color=ACCENT, zorder=5,
        bbox=dict(boxstyle="round,pad=0.45,rounding_size=0.5", fc="white", ec=ACCENT, lw=1.4))

# Column headers
for c, (title, sub) in enumerate(cols):
    ax.text(c + 0.5, 3.36, title, ha="center", va="bottom", fontsize=12.5,
            weight="bold", color=INK, linespacing=1.15)
    ax.text(c + 0.5, 3.30, sub, ha="center", va="top", fontsize=10, color=MUTED,
            style="italic", linespacing=1.15)

# Row headers
for r, (title, sub) in enumerate(rows):
    ax.text(-0.07, r + 0.88, title, ha="right", va="top", fontsize=12.5,
            weight="bold", color=INK, linespacing=1.05)
    ax.text(-0.07, r + 0.08, sub, ha="right", va="bottom", fontsize=10,
            color=MUTED, style="italic", linespacing=1.1)

# Axis titles with arrows
ax.annotate("", xy=(3.0, 3.78), xytext=(0.0, 3.78), annotation_clip=False,
            arrowprops=dict(arrowstyle="-|>,head_length=0.6,head_width=0.3", color=AXIS, lw=1.4))
ax.text(1.5, 3.84, "Relationship between behavior and individual characteristics",
        ha="center", va="bottom", fontsize=14, weight="bold", color=INK)
ax.annotate("", xy=(-0.72, 3.0), xytext=(-0.72, 0.0), annotation_clip=False,
            arrowprops=dict(arrowstyle="-|>,head_length=0.6,head_width=0.3", color=AXIS, lw=1.4))
ax.text(-0.8, 1.5, "Geographic variation in behavior", ha="right", va="center",
        rotation=90, fontsize=14, weight="bold", color=INK)

# ---- Save -------------------------------------------------------------------
# Paths are relative to the repository root (two folders above this script),
# so the script works no matter which folder it is run from.
OUT_DIR = FilePath(__file__).resolve().parents[2] / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)
for ext in ("png", "pdf"):
    fig.savefig(OUT_DIR / f"fig1.{ext}", dpi=300, bbox_inches="tight", facecolor="white")
print(f"Saved {OUT_DIR / 'fig1.png'} and {OUT_DIR / 'fig1.pdf'}")
