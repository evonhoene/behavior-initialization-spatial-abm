"""
Figure 9. Census tract-level associations between demographic characteristics and
(left) observed COVID-19 case rates and (middle, right) the simulated percentage of the
population ever infected under uniform and synthesized vaccination assignment.

Each point is a census tract. Dashed lines are linear fits for visual reference;
rho is Spearman's rank correlation coefficient. Also prints the rho values reported in
Section 4.4.

Inputs (relative paths):
    synthetic population/Input Data/FAIRFAX_census_tract_ACS_19FY_cleaned.xlsx
        2015-2019 ACS tract counts (the same file used for population synthesis).
        Percentages are calculated below from the counts.
    ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv
        One row per tract; `pct_ever_infected_mean` = proportion of the tract's agents ever
        infected, averaged over the 30 runs. "Imposed" = uniform scenario.
    Observed Data/observed_covid19_case_rates_by_tract_July2021.csv
        Observed cumulative COVID-19 cases per 100,000 by tract as of July 2021, from the
        Fairfax County ARPA Recovery Index (source: VEDSS). One tract has no observed value
        and is excluded, leaving 260 tracts.

Outputs:
    Figures/Figure 9/fig9.png (600 dpi), Figures/Figure 9/fig9.pdf

Run from the main repository folder, with no edits:
    python "Figures/Figure 9/fig9_demographic_correlations.py"

Requirements: Python 3, numpy, pandas, openpyxl, scipy, matplotlib.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
ACS_FILE = "synthetic population/Input Data/FAIRFAX_census_tract_ACS_19FY_cleaned.xlsx"
SIM_FILES = {
    "uniform": "ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv",
    "synthesized": "ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv",
}
OBS_FILE = "Observed Data/observed_covid19_case_rates_by_tract_July2021.csv"
Path("Figures/Figure 9").mkdir(parents=True, exist_ok=True)

for path in [ACS_FILE, OBS_FILE, *SIM_FILES.values()]:
    if not Path(path).exists():
        raise FileNotFoundError(f"File not found: {path}")

# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------
# Observed case rates (defines the study tracts)
df = pd.read_csv(OBS_FILE).rename(columns={"GEOID10": "GEOID"})

# Simulated mean proportion ever infected per tract -> percent
for name, path in SIM_FILES.items():
    sim = pd.read_csv(path)[["census_tract", "pct_ever_infected_mean"]]
    sim = sim.rename(columns={"census_tract": "GEOID", "pct_ever_infected_mean": name})
    sim[name] = sim[name] * 100
    df = df.merge(sim, on="GEOID", how="left")

# ACS tract counts -> percentages of the adult (18+) population
acs = pd.read_excel(ACS_FILE)
acs = acs[acs["GEOID"].isin(df["GEOID"])].copy()          # keep the study-area tracts only
acs["perc_bach"] = 100 * acs["bach"] / (acs["bach"] + acs["n_bach"])
acs["perc_income1_pct"] = 100 * acs["perc_income1"]          # household income < $25,000
acs["perc_race2"] = 100 * acs["race2"] / acs["total_race"]   # Black
acs["perc_age4"] = 100 * acs["age4"] / acs["total_pop_18o"]  # aged 65+
acs["perc_male"] = 100 * acs["male"] / (acs["male"] + acs["female"])
df = df.merge(acs[["GEOID", "perc_bach", "perc_income1_pct", "perc_race2", "perc_age4", "perc_male"]],
              on="GEOID", how="left")

df = df[df["cases_per_100k"].notna()].copy()   # drop the tract with no observed data (n = 260)
print(f"Tracts analysed: {len(df)}")

# Rows: (column, label shown under the row)
ROWS = [
    ("perc_bach",        "Bachelor's degree or higher (%)"),
    ("perc_income1_pct", "Income < $25,000 (%)"),
    ("perc_race2",       "Black (%)"),
    ("perc_age4",        "Aged 65+ (%)"),
    ("perc_male",        "Male (%)"),
]
# Columns: (data column, title, subtitle, y-limits)
COLS = [
    ("cases_per_100k", "Observed",    "Cases per 100,000", (0, 1600)),
    ("uniform",        "Uniform",     "Ever infected (%)", (5, 27)),
    ("synthesized",    "Synthesized", "Ever infected (%)", (5, 27)),
]

# ---------------------------------------------------------------------------
# Style
# ---------------------------------------------------------------------------
POINT_COLOR = "#3B6EA8"
LINE_COLOR = "#C0392B"
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 8,
    "axes.linewidth": 0.7,
    "pdf.fonttype": 42,  # editable text in PDF
})

# ---------------------------------------------------------------------------
# Figure: 5 demographic rows x 3 outcome columns
# ---------------------------------------------------------------------------
fig, axs = plt.subplots(len(ROWS), len(COLS), figsize=(7.2, 9.6), sharex="row")
rho_table = {}

for j, (ycol, title, subtitle, ylim) in enumerate(COLS):
    for i, (xcol, xlabel) in enumerate(ROWS):
        ax = axs[i, j]
        x, y = df[xcol].to_numpy(), df[ycol].to_numpy()

        ax.scatter(x, y, s=6, c=POINT_COLOR, alpha=0.7, lw=0)

        # Linear fit for visual reference
        slope, intercept = np.polyfit(x, y, 1)
        xs = np.linspace(np.nanmin(x), np.nanmax(x), 50)
        ax.plot(xs, intercept + slope * xs, color=LINE_COLOR, lw=1.1, ls="--")

        # Spearman rho, placed in the corner away from the trend line
        rho = spearmanr(x, y)[0]
        rho_table[(xlabel, title)] = rho
        xpos, ha = (0.97, "right") if slope < 0 else (0.03, "left")
        ax.text(xpos, 0.97, f"ρ = {rho:.2f}".replace("-", "−"), transform=ax.transAxes,
                ha=ha, va="top", fontsize=7.5,
                bbox=dict(facecolor="white", edgecolor="none", alpha=0.8, pad=1))

        ax.set_ylim(*ylim)
        ax.grid(color="#e8e8e8", lw=0.4)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=7, length=2.5)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

    # Column title and subtitle (what the y-axis shows)
    axs[0, j].set_title(title, fontsize=11, fontweight="bold", pad=16)
    axs[0, j].text(0.5, 1.06, subtitle, transform=axs[0, j].transAxes,
                   ha="center", va="bottom", fontsize=8, color="#444444")

# One bold label under each row; the synthesized column shares the uniform y-scale
for i, (_, xlabel) in enumerate(ROWS):
    axs[i, 1].set_xlabel(xlabel, fontsize=9, fontweight="bold", color="#111111", labelpad=4)
    axs[i, 2].tick_params(labelleft=False)

plt.tight_layout(h_pad=1.3, w_pad=0.8)
plt.savefig("Figures/Figure 9/fig9.pdf")
plt.savefig("Figures/Figure 9/fig9.png", dpi=600)
print("Saved Figures/Figure 9/fig9.png and Figures/Figure 9/fig9.pdf")

# ---------------------------------------------------------------------------
# Spearman rho values reported in Section 4.4
# ---------------------------------------------------------------------------
print(f"\n{'Characteristic':34s}{'Observed':>10s}{'Uniform':>10s}{'Synthesized':>13s}")
for _, xlabel in ROWS:
    vals = [rho_table[(xlabel, t)] for _, t, _, _ in COLS]
    print(f"{xlabel:34s}{vals[0]:10.2f}{vals[1]:10.2f}{vals[2]:13.2f}")
