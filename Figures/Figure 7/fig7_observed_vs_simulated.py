"""
Figure 7. Observed COVID-19 case rates versus the simulated percentage of the population
ever infected under (A) uniform and (B) synthesized vaccination assignment, by census tract.

Each point is a census tract; simulated values are averaged across the 30 model runs.
Also prints the Spearman rank correlations reported in Section 4.4
(rho = 0.18 for uniform and 0.44 for synthesized assignment).

Inputs (relative paths):
    ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv
        One row per tract; `pct_ever_infected_mean` = proportion of the tract's agents ever
        infected, averaged over the 30 runs. "Imposed" = uniform scenario.
    Observed Data/observed_covid19_case_rates_by_tract_July2021.csv
        Observed cumulative COVID-19 cases per 100,000 by tract as of July 2021, from the
        Fairfax County ARPA Recovery Index (source: VEDSS). One tract has no observed value
        and is excluded, leaving 260 tracts.

Outputs:
    Figures/Figure 7/fig7.png (600 dpi), Figures/Figure 7/fig7.pdf

Run from the main repository folder, with no edits:
    python "Figures/Figure 7/fig7_observed_vs_simulated.py"

Requirements: Python 3, pandas, scipy, matplotlib.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from scipy.stats import spearmanr

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
SIM_FILES = {
    "uniform": "ABM Outputs/Imposed Scenario/census_tract_batch_summary_statistics_IMPOSED_vaccine.csv",
    "synthesized": "ABM Outputs/Synthesized Scenario/census_tract_batch_summary_statistics_SYNTHESIZED_vaccine.csv",
}
OBS_FILE = "Observed Data/observed_covid19_case_rates_by_tract_July2021.csv"
Path("Figures/Figure 7").mkdir(parents=True, exist_ok=True)

for path in [OBS_FILE, *SIM_FILES.values()]:
    if not Path(path).exists():
        raise FileNotFoundError(f"File not found: {path}")

# ---------------------------------------------------------------------------
# Data: observed case rates joined to simulated mean % ever infected by tract
# ---------------------------------------------------------------------------
df = pd.read_csv(OBS_FILE).rename(columns={"GEOID10": "GEOID"})
for name, path in SIM_FILES.items():
    sim = pd.read_csv(path)[["census_tract", "pct_ever_infected_mean"]]
    sim = sim.rename(columns={"census_tract": "GEOID", "pct_ever_infected_mean": name})
    sim[name] = sim[name] * 100   # proportion -> percent
    df = df.merge(sim, on="GEOID", how="left")

df = df[df["cases_per_100k"].notna()].copy()   # drop the tract with no observed data (n = 260)
print(f"Tracts analysed: {len(df)}")

# ---------------------------------------------------------------------------
# Style
# ---------------------------------------------------------------------------
plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9,
    "axes.linewidth": 0.8,
    "pdf.fonttype": 42,  # editable text in PDF
})

# ---------------------------------------------------------------------------
# Figure: (A) uniform, (B) synthesized
# ---------------------------------------------------------------------------
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.4), sharey=True)
for ax, (col, panel) in zip(axs, [("uniform", "A"), ("synthesized", "B")]):
    ax.scatter(df[col], df["cases_per_100k"], s=16, c="#3B6EA8", alpha=0.75, lw=0)
    ax.set_title(panel, loc="left", fontsize=12, fontweight="bold")
    ax.set_xlim(5, 27)
    ax.set_ylim(0, 1600)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(color="#e6e6e6", lw=0.5)
    ax.set_axisbelow(True)

axs[0].set_ylabel("Observed case rate")
fig.supxlabel("Simulated population ever infected (%)", fontsize=9, y=0.07)
plt.tight_layout(rect=(0, 0.04, 1, 1))
plt.savefig("Figures/Figure 7/fig7.png", dpi=600)
plt.savefig("Figures/Figure 7/fig7.pdf")
print("Saved Figures/Figure 7/fig7.png and Figures/Figure 7/fig7.pdf")

# ---------------------------------------------------------------------------
# Spearman rank correlations reported in Section 4.4
# ---------------------------------------------------------------------------
for col in ("uniform", "synthesized"):
    rho, p = spearmanr(df[col], df["cases_per_100k"])
    print(f"Spearman rho, observed vs {col}: {rho:.2f} (p = {p:.2g})")
