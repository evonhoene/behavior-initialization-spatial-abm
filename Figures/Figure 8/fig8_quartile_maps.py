"""
Figure 8. Census tract-level quartiles of (A) observed COVID-19 case rates and the
percentage of the population ever infected in simulations using (B) uniform and
(C) synthesized vaccination assignment.

Quartiles are calculated separately for each map, so colours show each tract's relative
ranking within its own distribution. The published figure was styled in ArcGIS Pro
(Quantile classification, 4 classes); this script redraws it from the same data.

Quartiles are calculated over the 260 tracts with observed case data, the same tracts
used for the Spearman correlations in Figure 7. Tract 51059980100 has no observed case
data (shown in gray on map A) and contains only 9 agents, so it is left blank on maps B
and C, as in Figure 6.

Also prints the quartile breaks and, for each simulation, how many tracts fall in the
same quartile as the observed data.

Inputs (relative paths):
    Spatial Data/fairfax_census_tracts_2010.shp
    Observed Data/observed_covid19_case_rates_by_tract_July2021.csv
        Observed cumulative COVID-19 cases per 100,000 by tract as of July 2021
        (Fairfax County ARPA Recovery Index; source: VEDSS).
    ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv
        `pct_ever_infected_mean` = proportion of the tract's agents ever infected, averaged
        over the 30 runs. "Imposed" = uniform scenario.

Outputs:
    Figures/Figure 8/fig8.png (600 dpi)
    Figures/Figure 8/fig8_tract_quartiles.csv  (values and quartile of every tract on each map)

Run from the main repository folder, with no edits:
    python "Figures/Figure 8/fig8_quartile_maps.py"

Requirements: Python 3, numpy, pandas, geopandas, matplotlib.
"""
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import Patch

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
TRACTS = "Spatial Data/fairfax_census_tracts_2010.shp"
OBS = "Observed Data/observed_covid19_case_rates_by_tract_July2021.csv"
SIM = {
    "uniform": "ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv",
    "synthesized": "ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv",
}
Path("Figures/Figure 8").mkdir(parents=True, exist_ok=True)

for path in [TRACTS, OBS, *SIM.values()]:
    if not Path(path).exists():
        raise FileNotFoundError(f"File not found: {path}")

# ---------------------------------------------------------------------------
# Data: one row per tract with observed and simulated values
# ---------------------------------------------------------------------------
gdf = gpd.read_file(TRACTS)
gdf["GEOID10"] = gdf["GEOID10"].astype("int64")
gdf = gdf.merge(pd.read_csv(OBS), on="GEOID10", how="left")
for name, path in SIM.items():
    sim = pd.read_csv(path)[["census_tract", "pct_ever_infected_mean"]]
    sim = sim.rename(columns={"census_tract": "GEOID10", "pct_ever_infected_mean": f"pct_infected_{name}"})
    sim[f"pct_infected_{name}"] *= 100            # proportion -> percent
    gdf = gdf.merge(sim, on="GEOID10", how="left")

has_obs = gdf["cases_per_100k"].notna()          # 260 tracts with observed data

# ---------------------------------------------------------------------------
# Quartiles, calculated separately for each map (1 = lowest, 4 = highest)
# ---------------------------------------------------------------------------
MAPS = [  # (panel letter, column)
    ("A", "cases_per_100k"),
    ("B", "pct_infected_uniform"),
    ("C", "pct_infected_synthesized"),
]
breaks = {}
for letter, col in MAPS:
    q, edges = pd.qcut(gdf.loc[has_obs, col], 4, labels=[1, 2, 3, 4], retbins=True)
    gdf.loc[has_obs, f"quartile_{letter}"] = q.astype(int)
    breaks[letter] = edges

# ---------------------------------------------------------------------------
# Figure: maps A, B, C stacked vertically with one shared legend
# ---------------------------------------------------------------------------
COLORS = {1: "#c2e6fb", 2: "#42a3f5", 3: "#0b55d4", 4: "#0a2671"}
NO_DATA = "#a0a0a0"
plot_gdf = gdf.to_crs(26918)                       # UTM zone 18N for a true-shape map

fig, axes = plt.subplots(3, 1, figsize=(4.4, 10.8))
for ax, (letter, col) in zip(axes, MAPS):
    qcol = f"quartile_{letter}"
    valid = plot_gdf[qcol].notna()
    plot_gdf[valid].plot(ax=ax, color=plot_gdf.loc[valid, qcol].astype(int).map(COLORS),
                         edgecolor="#b0b0b0", linewidth=0.3)
    # Tract without observed data: gray on the observed map, blank on simulated maps
    plot_gdf[~valid].plot(ax=ax, color=NO_DATA if letter == "A" else "white",
                          edgecolor="#b0b0b0", linewidth=0.3)
    ax.text(0.15, 0.72, f"{letter}.", transform=ax.transAxes, fontsize=16, fontweight="bold")
    ax.set_axis_off()

handles = [Patch(facecolor=COLORS[k], edgecolor="none") for k in (1, 2, 3, 4)]
handles.append(Patch(facecolor=NO_DATA, edgecolor="none"))
fig.legend(handles, ["Q1 (lowest)", "Q2", "Q3", "Q4 (highest)", "No Data"], title="Quartile",
           loc="lower left", bbox_to_anchor=(0.02, 0.02), frameon=False, fontsize=9,
           title_fontproperties={"weight": "bold", "size": 10}, alignment="left",
           handlelength=1.6, handleheight=1.1, labelspacing=0.25)
plt.subplots_adjust(hspace=0.02, left=0, right=1, top=1, bottom=0)
fig.savefig("Figures/Figure 8/fig8.png", dpi=600, bbox_inches="tight", facecolor="white")
plt.close(fig)
print("Saved Figures/Figure 8/fig8.png")

# ---------------------------------------------------------------------------
# Quartile breaks and agreement with the observed quartiles
# ---------------------------------------------------------------------------
print(f"\nTracts classified: {has_obs.sum()}")
units = {"A": "cases per 100,000", "B": "% ever infected", "C": "% ever infected"}
for letter, col in MAPS:
    e = breaks[letter]
    print(f"Map {letter} quartile breaks ({units[letter]}): "
          + " | ".join(f"{e[i]:.2f}-{e[i + 1]:.2f}" for i in range(4)))

obs_q = gdf.loc[has_obs, "quartile_A"]
for letter, name in (("B", "uniform"), ("C", "synthesized")):
    same = int((gdf.loc[has_obs, f"quartile_{letter}"] == obs_q).sum())
    print(f"{name.capitalize():11s}: {same} of {has_obs.sum()} tracts ({same / has_obs.sum():.0%}) "
          f"in the same quartile as observed")

gdf.drop(columns="geometry").to_csv("Figures/Figure 8/fig8_tract_quartiles.csv", index=False)
print("\nSaved Figures/Figure 8/fig8_tract_quartiles.csv")
