"""
Figure 5. Demographic disparities in infection under uniform and synthesized
vaccination assignment.

Panel A: mean percentage of each demographic group ever infected across the 30 runs.
Panel B: odds ratios (ORs) from logistic regression models predicting whether an agent
         was ever infected. One model was fit per run; the coefficients are averaged
         across the 30 runs and then converted to ORs (OR = exp(mean coefficient)).
         Filled markers: p < 0.05 in more than 90% of runs.
         Hollow markers: p < 0.05 in 90% or fewer runs.

Also prints the numbers reported in Section 4.2 and the largest standard deviation
across runs given in the figure caption.

Inputs (relative paths; produced by the ABM, see ABM/). "Imposed" = uniform scenario.
    ABM Outputs/Imposed Scenario/demographic_infection_rate_summary_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/demographic_infection_rate_summary_SYNTHESIZED_vaccine.csv
        One row per demographic group; `Mean` = mean proportion ever infected over 30 runs.
    ABM Outputs/Imposed Scenario/logistic_regression_ever_infected_models_IMPOSED_vaccine.csv
    ABM Outputs/Synthesized Scenario/logistic_regression_ever_infected_models_SYNTHESIZED_vaccine.csv
        One row per run (`Model`) and variable, with `Coefficient` and `P_Value`.

Output:
    Figures/Figure 5/fig5.png (600 dpi)

Run from the main repository folder, with no edits:
    python "Figures/Figure 5/fig5_demographic_disparities.py"

Requirements: Python 3, numpy, pandas, matplotlib.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
rate_files = {
    "Uniform": "ABM Outputs/Imposed Scenario/demographic_infection_rate_summary_IMPOSED_vaccine.csv",
    "Synthesized": "ABM Outputs/Synthesized Scenario/demographic_infection_rate_summary_SYNTHESIZED_vaccine.csv",
}
model_files = {
    "Uniform": "ABM Outputs/Imposed Scenario/logistic_regression_ever_infected_models_IMPOSED_vaccine.csv",
    "Synthesized": "ABM Outputs/Synthesized Scenario/logistic_regression_ever_infected_models_SYNTHESIZED_vaccine.csv",
}
out_path = "Figures/Figure 5/fig5.png"
Path("Figures/Figure 5").mkdir(parents=True, exist_ok=True)

for path in list(rate_files.values()) + list(model_files.values()):
    if not Path(path).exists():
        raise FileNotFoundError(f"File not found: {path}")

# Variable names used in the model outputs -> labels shown in the figure
labels = {
    "age4": "Aged 65+",
    "income1": "Income < $25,000",
    "race2": "Black",
    "male": "Male",
    "bach": "Bachelor's Degree+",
}
conditions = ["Uniform", "Synthesized"]
colors = {"Uniform": "#0072B2", "Synthesized": "#D55E00"}
SIG_THRESHOLD = 0.90  # share of runs with p < 0.05 needed for a filled marker

# ---------------------------------------------------------------------------
# Panel A data: mean percentage ever infected by group (proportion x 100)
# ---------------------------------------------------------------------------
pct, sd = {}, {}
for c in conditions:
    df = pd.read_csv(rate_files[c])
    df["var"] = df["Demographic"].str.replace("_infection_rate", "", regex=False)
    df = df.set_index("var")
    pct[c] = {labels[v]: 100 * df.loc[v, "Mean"] for v in labels}
    sd[c] = {labels[v]: 100 * df.loc[v, "Std"] for v in labels}   # SD across the 30 runs

# ---------------------------------------------------------------------------
# Panel B data: odds ratios and significance from the 30 per-run models
# ---------------------------------------------------------------------------
odds, share_sig = {}, {}
for c in conditions:
    df = pd.read_csv(model_files[c])
    df = df[df["Variable"].isin(labels)]
    by_var = df.groupby("Variable")
    mean_coef = by_var["Coefficient"].mean()                  # average over runs
    sig = by_var["P_Value"].apply(lambda p: (p < 0.05).mean())  # share of runs with p < 0.05
    odds[c] = {labels[v]: float(np.exp(mean_coef[v])) for v in labels}
    share_sig[c] = {labels[v]: float(sig[v]) for v in labels}

# Hollow markers for associations significant in 90% or fewer of the runs
nonsig = {(c, g) for c in conditions for g in labels.values() if share_sig[c][g] <= SIG_THRESHOLD}

# Order groups by the difference in % ever infected (largest at top)
diff = {g: pct["Synthesized"][g] - pct["Uniform"][g] for g in labels.values()}
groups = sorted(diff, key=lambda g: diff[g], reverse=True)
y = np.arange(len(groups))

# ---------------------------------------------------------------------------
# Figure
# ---------------------------------------------------------------------------
fig, (axA, axB) = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True,
                               gridspec_kw={"wspace": 0.08})

# ---- Panel A: % ever infected (dumbbell) ----
for i, g in enumerate(groups):
    lo, hi = sorted([pct["Uniform"][g], pct["Synthesized"][g]])
    axA.plot([lo, hi], [y[i]] * 2, color="#B4B2A9", linewidth=1.4, alpha=0.6, zorder=1)
for c in conditions:
    axA.scatter([pct[c][g] for g in groups], y, color=colors[c], s=60, zorder=3, label=c)
# Value labels sit on the outer side of each dot (away from its partner)
for i, g in enumerate(groups):
    u, sy = pct["Uniform"][g], pct["Synthesized"][g]
    for c, v, other in (("Uniform", u, sy), ("Synthesized", sy, u)):
        left = v < other
        axA.text(v + (-0.6 if left else 0.6), y[i] - 0.22, f"{v:.2f}",
                 color=colors[c], fontsize=9, ha="right" if left else "left",
                 va="center", zorder=4,
                 bbox=dict(facecolor="white", edgecolor="none", pad=0.6, alpha=0.8))
axA.set_xlim(5, 28.5)
axA.set_xlabel("Percentage of Population")
axA.set_title("A", loc="left", fontsize=14, fontweight="bold")

# ---- Panel B: odds ratios (dumbbell) ----
for i, g in enumerate(groups):
    axB.plot([odds[c][g] for c in conditions], [y[i]] * 2,
             color="#B4B2A9", linewidth=1.4, alpha=0.6, zorder=1)
for c in conditions:
    face = ["white" if (c, g) in nonsig else colors[c] for g in groups]
    axB.scatter([odds[c][g] for g in groups], y, facecolors=face, edgecolors=colors[c],
                s=60, linewidth=1.5, zorder=3)
for i, g in enumerate(groups):
    u, sy = odds["Uniform"][g], odds["Synthesized"][g]
    for c, v, other in (("Uniform", u, sy), ("Synthesized", sy, u)):
        left = v < other
        axB.text(v + (-0.035 if left else 0.035), y[i] - 0.22, f"{v:.2f}",
                 color=colors[c], fontsize=9, ha="right" if left else "left",
                 va="center", zorder=4,
                 bbox=dict(facecolor="white", edgecolor="none", pad=0.6, alpha=0.8))
axB.axvline(1, color="black", linewidth=0.8, linestyle="--", zorder=0)  # OR = 1: no association
axB.set_xlim(0.25, 1.95)
axB.set_xticks(np.round(np.arange(0.4, 1.9, 0.1), 1))
axB.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, p: f"{x:g}"))
plt.setp(axB.get_xticklabels(), rotation=45, ha="right")
axB.set_xlabel("Odds Ratio")
axB.set_title("B", loc="left", fontsize=14, fontweight="bold")

# ---- Shared formatting ----
axA.set_yticks(y)
axA.set_yticklabels(groups, fontsize=12)
axA.invert_yaxis()
for ax in (axA, axB):
    ax.tick_params(axis="both", labelsize=10)
    ax.tick_params(axis="y", length=0)
    ax.spines[["top", "right"]].set_visible(False)

handles = [plt.Line2D([0], [0], marker="o", linestyle="", markersize=8,
                      markerfacecolor=colors[c], markeredgecolor=colors[c]) for c in conditions]
fig.legend(handles, conditions, title="Assignment Type:", loc="upper center", ncol=2,
           bbox_to_anchor=(0.5, 1.13), frameon=False, fontsize=11, title_fontsize=11)

fig.savefig(out_path, dpi=600, bbox_inches="tight")
plt.close(fig)
print(f"Saved {out_path}")

# ---------------------------------------------------------------------------
# Numbers reported in Section 4.2
# ---------------------------------------------------------------------------
print("\nGroup                   % ever infected (U / S / diff)    OR (U / S)   share p<0.05 (U / S)")
for g in groups:
    # difference of the rounded percentages, as reported in the text
    d = round(pct['Synthesized'][g], 2) - round(pct['Uniform'][g], 2)
    print(f"{g:22s}  {pct['Uniform'][g]:6.2f} / {pct['Synthesized'][g]:6.2f} / {d:+6.2f}"
          f"      {odds['Uniform'][g]:.2f} / {odds['Synthesized'][g]:.2f}"
          f"      {share_sig['Uniform'][g]:.0%} / {share_sig['Synthesized'][g]:.0%}")
max_sd = max(v for c in conditions for v in sd[c].values())
print(f"\nLargest SD of % ever infected across runs (caption): {max_sd:.2f} percentage points")
