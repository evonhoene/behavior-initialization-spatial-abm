"""
Figure 6. Census tract-level patterns of vaccination and simulated infection in Fairfax
County and the City of Fairfax, Virginia.
    (A) % vaccinated, uniform assignment      (B) % vaccinated, synthesized assignment
    (C) mean % ever infected, uniform         (D) mean % ever infected, synthesized
    (E) difference in mean % ever infected (synthesized - uniform, percentage points)

The published figure was styled in ArcGIS Pro. This script redraws it from the same data
with the same manually set, equal-interval class breaks (A/B share breaks, C/D share
breaks), and calculates every number reported in Section 4.3:
    - range of tract vaccination coverage under each approach
    - Global Moran's I of tract vaccination coverage under each approach
    - range of tract mean % ever infected under each approach
    - number of overlapping tracts in the top 10% of % ever infected
    - number of high-SVI tracts (overall SVI percentile >= 0.75) in the upper quartile
      of the difference in % ever infected
and the overall percentage of agents vaccinated under each approach (Section 3.1.3).

Moran's I uses the same settings as the ArcGIS Pro Spatial Autocorrelation (Global
Moran's I) tool defaults: inverse distance weights, Euclidean distance between tract
centroids (UTM zone 18N, metres), a distance threshold that gives every tract at least
one neighbour, row standardization, and p-values from the normal approximation.

Inputs (relative paths):
    Spatial Data/fairfax_census_tracts_2010.shp
        2010 census tract boundaries for Fairfax County and the City of Fairfax (261 tracts).
    ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_IMPOSED_vaccine_behavior.zip
    ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.zip
        ABM input populations (one row per agent; read directly from the zips);
        `census_tract` and `vaccinated` are used to calculate the % of each tract's agents
        vaccinated under each approach.
    ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv
        `pct_ever_infected_mean` = proportion of the tract's agents ever infected, averaged
        over the 30 runs. "Imposed" = uniform scenario.
    Observed Data/cdc_atsdr_svi2022_fairfax_tracts.csv
        CDC/ATSDR Social Vulnerability Index 2022, overall percentile ranking (RPL_THEMES),
        joined to the tracts by tract FIPS code.

Outputs:
    Figures/Figure 6/fig6.png (600 dpi)
    Figures/Figure 6/fig6_tract_values.csv  (every mapped value and class, one row per tract)

Run from the main repository folder, with no edits:
    python "Figures/Figure 6/fig6_spatial_patterns.py"

Requirements: Python 3, numpy, pandas, geopandas, libpysal, esda, matplotlib.
"""
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from esda.moran import Moran
from libpysal.weights import DistanceBand
from libpysal.weights.util import min_threshold_distance
from matplotlib.patches import Patch

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
TRACTS = "Spatial Data/fairfax_census_tracts_2010.shp"
ABM_INPUT = {   # read directly from the zips
    "uniform": "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_IMPOSED_vaccine_behavior.zip",
    "synthesized": "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.zip",
}
SIM = {
    "uniform": "ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv",
    "synthesized": "ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv",
}
SVI = "Observed Data/cdc_atsdr_svi2022_fairfax_tracts.csv"
Path("Figures/Figure 6").mkdir(parents=True, exist_ok=True)

for path in [TRACTS, SVI, *ABM_INPUT.values(), *SIM.values()]:
    if not Path(path).exists():
        raise FileNotFoundError(f"File not found: {path}")

# Tract left blank on the infection maps (C-E): it contains only 9 agents, so its
# infection percentages are unstable. It is shown on the vaccination maps (A-B) and is
# included in all calculations below.
NOT_MAPPED = [51059980100]

# ---------------------------------------------------------------------------
# Data: one row per tract with every mapped value
# ---------------------------------------------------------------------------
gdf = gpd.read_file(TRACTS)
gdf["GEOID10"] = gdf["GEOID10"].astype("int64")
# % of each tract's agents vaccinated under each approach
overall_vacc = {}   # overall % of agents vaccinated (reported in Section 3.1.3)
for name, path in ABM_INPUT.items():
    agents = pd.read_csv(path, usecols=["census_tract", "vaccinated"])
    overall_vacc[name] = (len(agents), 100 * agents["vaccinated"].mean())
    vacc = (agents.groupby("census_tract")["vaccinated"].mean() * 100).rename(f"pct_vaccinated_{name}")
    gdf = gdf.merge(vacc, left_on="GEOID10", right_index=True, how="left")
for name, path in SIM.items():
    sim = pd.read_csv(path)[["census_tract", "pct_ever_infected_mean"]]
    sim = sim.rename(columns={"census_tract": "GEOID10", "pct_ever_infected_mean": f"pct_infected_{name}"})
    sim[f"pct_infected_{name}"] *= 100            # proportion -> percent
    gdf = gdf.merge(sim, on="GEOID10", how="left")
gdf["difference"] = gdf["pct_infected_synthesized"] - gdf["pct_infected_uniform"]

svi = pd.read_csv(SVI)[["FIPS", "RPL_THEMES"]].rename(columns={"FIPS": "GEOID10", "RPL_THEMES": "svi_overall"})
svi.loc[svi["svi_overall"] < 0, "svi_overall"] = np.nan   # CDC codes missing values as -999
gdf = gdf.merge(svi, on="GEOID10", how="left")

# ---------------------------------------------------------------------------
# Class breaks (manual, equal interval; same as the published figure).
# Classes are closed on the right, e.g. (58, 61] is shown as "58.01 - 61.00".
# ---------------------------------------------------------------------------
CLASSES = {
    "vacc": {
        "bins": [-np.inf, 58, 61, 64, 67, 70, 73, np.inf],
        "labels": ["55.00 – 58.00", "58.01 – 61.00", "61.01 – 64.00", "64.01 – 67.00",
                   "67.01 – 70.00", "70.01 – 73.00", "73.01 – 76.00"],
        "colors": ["#ffffcc", "#c7e9b4", "#7fcdbb", "#41b6c4", "#1d91c0", "#225ea8", "#0c2c84"],
        "title": "Percent of\nPopulation\nVaccinated",
    },
    "infected": {
        "bins": [-np.inf, 10, 13, 16, 19, 22, np.inf],
        "labels": ["≤ 10.00", "10.01 – 13.00", "13.01 – 16.00", "16.01 – 19.00",
                   "19.01 – 22.00", "≥ 22.01"],
        "colors": ["#ffffd4", "#fee391", "#fec44f", "#fe9929", "#d95f0e", "#993404"],
        "title": "Percent of\nPopulation\nEver Infected",
    },
    "difference": {
        "bins": [-np.inf, -2, -1, 1, 2, 4, 6, np.inf],
        "labels": ["≤ −2.00", "−1.99 – −1.00", "−0.99 – 1.00", "1.01 – 2.00",
                   "2.01 – 4.00", "4.01 – 6.00", "≥ 6.01"],
        "colors": ["#4393c3", "#d1e5f0", "#e9ecef", "#fddbc7", "#f4a582", "#d6604d", "#b2182b"],
        "title": "Difference in\nInfection Rates\n(Synthesized – Uniform)",
    },
}

def classify(values, scheme):
    """Return the class index (0, 1, ...) of each value for a classification scheme."""
    return pd.cut(values, bins=CLASSES[scheme]["bins"], labels=False, right=True)

PANELS = [  # (panel letter, column, scheme)
    ("A", "pct_vaccinated_uniform", "vacc"),
    ("B", "pct_vaccinated_synthesized", "vacc"),
    ("C", "pct_infected_uniform", "infected"),
    ("D", "pct_infected_synthesized", "infected"),
    ("E", "difference", "difference"),
]
for letter, col, scheme in PANELS:
    gdf[f"class_{letter}"] = classify(gdf[col], scheme)

# ---------------------------------------------------------------------------
# Figure: maps A-B (top), C-D (middle), E (bottom centre), legends on the left
# ---------------------------------------------------------------------------
plot_gdf = gdf.to_crs(26918)  # UTM zone 18N for a true-shape map

fig = plt.figure(figsize=(8.5, 10.2))
positions = {  # [left, bottom, width, height] in figure coordinates
    "A": [0.03, 0.66, 0.48, 0.33], "B": [0.50, 0.66, 0.48, 0.33],
    "C": [0.03, 0.33, 0.48, 0.33], "D": [0.50, 0.33, 0.48, 0.33],
    "E": [0.32, 0.00, 0.48, 0.33],
}
for letter, col, scheme in PANELS:
    ax = fig.add_axes(positions[letter])
    colors = np.array(CLASSES[scheme]["colors"])
    mapped = ~plot_gdf["GEOID10"].isin(NOT_MAPPED) if scheme != "vacc" else plot_gdf["GEOID10"].notna()
    plot_gdf[~mapped].plot(ax=ax, color="white", edgecolor="#9a9a9a", linewidth=0.3)
    plot_gdf[mapped].plot(ax=ax, color=colors[plot_gdf.loc[mapped, f"class_{letter}"].astype(int)],
                          edgecolor="#9a9a9a" if scheme != "vacc" else "#d0d0d0", linewidth=0.3)
    ax.text(0.17, 0.78, f"{letter}.", transform=ax.transAxes, fontsize=16, fontweight="bold")
    ax.set_axis_off()

# Legends (one per classification scheme)
legend_pos = {"vacc": (0.02, 0.80), "infected": (0.02, 0.47), "difference": (0.02, 0.14)}
for scheme, (x, y) in legend_pos.items():
    handles = [Patch(facecolor=c, edgecolor="#9a9a9a", linewidth=0.3) for c in CLASSES[scheme]["colors"]]
    fig.legend(handles, CLASSES[scheme]["labels"], title=CLASSES[scheme]["title"],
               loc="upper left", bbox_to_anchor=(x, y), frameon=False, fontsize=9,
               title_fontproperties={"weight": "bold", "size": 10},
               handlelength=1.6, handleheight=1.1, labelspacing=0.25, alignment="left")

fig.savefig("Figures/Figure 6/fig6.png", dpi=600, bbox_inches="tight", facecolor="white")
plt.close(fig)
print("Saved Figures/Figure 6/fig6.png")

# ---------------------------------------------------------------------------
# Metrics reported in Section 4.3
# ---------------------------------------------------------------------------
print(f"\nTracts: {len(gdf)}")

# Overall % of agents vaccinated under each approach (Section 3.1.3)
for name, (n, pct) in overall_vacc.items():
    print(f"Vaccinated overall, {name:11s}: {pct:.1f}% of {n:,} agents")

# Ranges of tract vaccination coverage and Global Moran's I
proj = gdf.to_crs(26918)
centroids = np.column_stack([proj.centroid.x, proj.centroid.y])
threshold = min_threshold_distance(centroids)        # every tract has >= 1 neighbour
w = DistanceBand(centroids, threshold=threshold, binary=False, alpha=-1, silence_warnings=True)
w.transform = "r"                                    # row standardization
print(f"\nMoran's I weights: inverse distance, threshold = {threshold:,.0f} m, row-standardized")
for name in ("uniform", "synthesized"):
    v = gdf[f"pct_vaccinated_{name}"]
    mi = Moran(v.to_numpy(), w, permutations=0)
    print(f"Vaccination, {name:11s}: range {v.min():.2f}-{v.max():.2f}%  "
          f"Global Moran's I = {mi.I:.3f} (z = {mi.z_norm:.2f}, p = {mi.p_norm:.3g})")

# Ranges of tract mean % ever infected
print()
for name in ("uniform", "synthesized"):
    v = gdf[f"pct_infected_{name}"]
    print(f"% ever infected, {name:11s}: range {v.min():.2f}-{v.max():.2f}%")
print(f"Difference (synthesized - uniform): range {gdf['difference'].min():.2f} "
      f"to {gdf['difference'].max():.2f} percentage points; "
      f"{(gdf['difference'] >= 6).sum()} tracts >= 6 percentage points")

# Overlap of the top 10% of tracts by % ever infected
n_top = int(np.ceil(0.10 * len(gdf)))
top_u = set(gdf.nlargest(n_top, "pct_infected_uniform")["GEOID10"])
top_s = set(gdf.nlargest(n_top, "pct_infected_synthesized")["GEOID10"])
print(f"\nTop 10% ({n_top} tracts): {len(top_u & top_s)} tracts overlap between approaches")

# High-SVI tracts in the upper quartile of the difference
q3 = gdf["difference"].quantile(0.75)
high_svi = gdf[gdf["svi_overall"] >= 0.75]
n_hit = int((high_svi["difference"] >= q3).sum())
print(f"Upper quartile of difference: >= {q3:.2f} percentage points")
print(f"High-SVI tracts (overall SVI >= 0.75): {len(high_svi)}; "
      f"{n_hit} ({n_hit / len(high_svi):.0%}) in the upper quartile of the difference")

# Save every mapped value and class so the maps can be checked or restyled elsewhere
gdf.drop(columns="geometry").to_csv("Figures/Figure 6/fig6_tract_values.csv", index=False)
print("\nSaved Figures/Figure 6/fig6_tract_values.csv")
