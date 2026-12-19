"""
Figure 4. Epidemic curves under uniform and synthesized vaccination assignment.

Top panel:    average percentage of the agent population that was infectious at each
              time step, averaged across the 30 model runs, for the baseline (no
              behavior), uniform, and synthesized scenarios.
Bottom panel: difference in the percentage infectious, synthesized minus uniform.

Also prints the metrics reported in Section 4.1 (maximum daily difference and when
it occurred).

Inputs (relative paths; produced by the ABM, see ABM/):
    ABM Outputs/Baseline (No Behavior)/no_behavior_summary_per_tick.csv
    ABM Outputs/Imposed Scenario/IMPOSED_vaccine_batch_summary_per_tick.csv
    ABM Outputs/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summary_per_tick.csv
    Each file has one row per simulation tick (1 tick = 1 hour). The columns used are
    `days` (tick / 24) and `mean_pct_infectious` (percentage of agents infectious,
    averaged across the 30 runs). "Imposed" is the file name used for the uniform scenario.

Output:
    Figures/Figure 4/fig4.png (600 dpi)

Run from the main repository folder, with no edits:
    python "Figures/Figure 4/fig4_epidemic_curves.py"

Requirements: Python 3, pandas, matplotlib.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
files = {
    "Baseline": "ABM Outputs/Baseline (No Behavior)/no_behavior_summary_per_tick.csv",
    "Uniform": "ABM Outputs/Imposed Scenario/IMPOSED_vaccine_batch_summary_per_tick.csv",
    "Synthesized": "ABM Outputs/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summary_per_tick.csv",
}
out_path = "Figures/Figure 4/fig4.png"
Path("Figures/Figure 4").mkdir(parents=True, exist_ok=True)

# Line colours and styles (same as in the manuscript)
COLOR_BASELINE = "#92918C"   # gray, dotted
COLOR_UNIFORM = "#8FC2EE"    # light blue, solid
COLOR_SYNTH = "#1F5F99"      # dark blue, dashed

# ---------------------------------------------------------------------------
# Load the per-tick summaries
# ---------------------------------------------------------------------------
for name, path in files.items():
    if not Path(path).exists():
        raise FileNotFoundError(f"{name} file not found: {path}")
data = {name: pd.read_csv(path) for name, path in files.items()}

# ---------------------------------------------------------------------------
# Difference curve: synthesized minus uniform, matched on time
# ---------------------------------------------------------------------------
merged = pd.merge(
    data["Uniform"][["days", "mean_pct_infectious"]],
    data["Synthesized"][["days", "mean_pct_infectious"]],
    on="days", suffixes=("_uniform", "_synthesized"),
)
merged["difference"] = merged["mean_pct_infectious_synthesized"] - merged["mean_pct_infectious_uniform"]

# ---------------------------------------------------------------------------
# Plot: epidemic curves (top) and difference (bottom), sharing the time axis
# ---------------------------------------------------------------------------
fig, (ax_top, ax_bottom) = plt.subplots(
    2, 1, figsize=(5.4, 6.8), sharex=True, gridspec_kw={"height_ratios": [3, 1]}
)

ax_top.plot(data["Baseline"]["days"], data["Baseline"]["mean_pct_infectious"],
            color=COLOR_BASELINE, linewidth=2.2, linestyle=":", zorder=1,
            label="Baseline (No Behavior)")
ax_top.plot(data["Uniform"]["days"], data["Uniform"]["mean_pct_infectious"],
            color=COLOR_UNIFORM, linewidth=2.0, linestyle="-", zorder=3, label="Uniform")
ax_top.plot(data["Synthesized"]["days"], data["Synthesized"]["mean_pct_infectious"],
            color=COLOR_SYNTH, linewidth=2.0, linestyle=(0, (4, 2)), zorder=3, label="Synthesized")
ax_top.set_xlim(left=0)
ax_top.set_ylim(bottom=0)
ax_top.set_ylabel("Average Percent of Infectious Population", fontweight=560, fontsize=11)
ax_top.legend(fontsize=9, loc="upper right")

ax_bottom.axhline(0, color="black", linewidth=0.8, linestyle="--", zorder=1)
ax_bottom.plot(merged["days"], merged["difference"], color=COLOR_UNIFORM, linewidth=1.5, zorder=2)
ax_bottom.fill_between(merged["days"], merged["difference"], 0, color=COLOR_UNIFORM, alpha=0.15, zorder=1)
ax_bottom.set_xlabel("Days", fontsize=11)
ax_bottom.set_ylabel("Difference (%)", fontweight=560, fontsize=11)

plt.tight_layout()
plt.savefig(out_path, dpi=600, bbox_inches="tight")
print(f"Saved {out_path}")

# ---------------------------------------------------------------------------
# Metrics reported in Section 4.1
# ---------------------------------------------------------------------------
i_max = merged["difference"].abs().idxmax()
print(f"Maximum difference (synthesized - uniform): "
      f"{merged.loc[i_max, 'difference']:.2f} percentage points on day {merged.loc[i_max, 'days']:.1f}")
for name in ("Uniform", "Synthesized"):
    d = data[name]
    j = d["mean_pct_infectious"].idxmax()
    print(f"{name}: peak {d.loc[j, 'mean_pct_infectious']:.2f}% infectious on day {d.loc[j, 'days']:.1f}")
