"""
Table 1. Summary statistics of the percentage of the agent population ever infected under
the baseline (no behavior), uniform, and synthesized vaccination assignment scenarios,
across 30 independent model runs.

Also prints the numbers reported in Section 4.1: the mean percentage ever infected in each
scenario, the difference between the synthesized and uniform scenarios, and the largest
standard deviation across scenarios.

Inputs (relative paths; produced by the ABM, see ABM/). "Imposed" = uniform scenario.
    ABM Outputs/Baseline (No Behavior)/all_batches_NO_behavior_summarized_metrics.csv
    ABM Outputs/Imposed Scenario/IMPOSED_vaccine_batch_summarized_metrics.csv
    ABM Outputs/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summarized_metrics.csv
    Each file has one row per model run (`Batch`, 30 rows). The column used is
    `Percent Ever Infected`: the proportion of all 893,834 agents infected at least once
    during the 50-day simulation.

Output:
    Tables/Table 1/table1.csv

Run from the main repository folder, with no edits:
    python "Tables/Table 1/table1_ever_infected.py"

Requirements: Python 3, pandas.
"""
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
files = {
    "Baseline": "ABM Outputs/Baseline (No Behavior)/all_batches_NO_behavior_summarized_metrics.csv",
    "Uniform": "ABM Outputs/Imposed Scenario/IMPOSED_vaccine_batch_summarized_metrics.csv",
    "Synthesized": "ABM Outputs/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summarized_metrics.csv",
}
out_path = "Tables/Table 1/table1.csv"
Path("Tables/Table 1").mkdir(parents=True, exist_ok=True)

for name, path in files.items():
    if not Path(path).exists():
        raise FileNotFoundError(f"{name} file not found: {path}")

# ---------------------------------------------------------------------------
# Percentage ever infected in each of the 30 runs (proportion x 100)
# ---------------------------------------------------------------------------
runs = {}
for name, path in files.items():
    df = pd.read_csv(path)
    runs[name] = df["Percent Ever Infected"] * 100
    print(f"{name}: {len(df)} runs")

# ---------------------------------------------------------------------------
# Table 1: mean, standard deviation (sample, n - 1), minimum and maximum across runs
# ---------------------------------------------------------------------------
table = pd.DataFrame({
    name: {
        "Mean": v.mean(),
        "Standard Deviation": v.std(ddof=1),
        "Minimum": v.min(),
        "Maximum": v.max(),
    }
    for name, v in runs.items()
}).round(2)
table.index.name = "Summarized metric (%)"
table.to_csv(out_path)

print("\nTable 1. Percentage of agents ever infected across 30 runs")
print(table.to_string())
print(f"\nSaved {out_path}")

# ---------------------------------------------------------------------------
# Numbers reported in Section 4.1
# ---------------------------------------------------------------------------
diff = runs["Synthesized"].mean() - runs["Uniform"].mean()
max_sd = max(runs["Uniform"].std(ddof=1), runs["Synthesized"].std(ddof=1))
print(f"\nDifference in mean % ever infected (synthesized - uniform): {diff:.2f} percentage points")
print(f"Largest standard deviation (uniform, synthesized): {max_sd:.2f} percentage points")
