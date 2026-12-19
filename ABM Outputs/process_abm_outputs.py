"""
Post-processing of the ABM runs: creates every file in the `ABM Outputs/` folder from the
agent logs of the 30 independent model runs of each scenario.

Scenarios (folder in `ABM Outputs/`; file prefix used by the ABM; "Imposed" = uniform):
    Baseline (No Behavior)   NO_behavior_batch
    Imposed Scenario         IMPOSED_vaccine_batch
    Synthesized Scenario     SYNTHESIZED_vaccine_batch

The script has two stages.

STAGE 1  (raw agent logs -> compact per-run results)
    Input:  ABM/output/<prefix>/<prefix>.csv, <prefix>_1.csv, <prefix>_2.csv, ...
            One agent log per run, written by the ABM (see ABM/config/). Each row
            is one agent at one hourly tick, with columns tick, agent_id, disease_state, x, y,
            n_infected, agents_contacted. The first run has no number (batch 0).
    Steps:  1a. Convert each CSV to Parquet (zstd compression) so it can be read quickly.
            1b. For each run and agent: ever infected (agent was ever in the "Exposed" state)
                and number of infection events (number of separate times the agent entered
                the "Exposed" state). All runs are joined into one table.
            1c. For each run: number of agents in the "Infectious" state at each tick.
    Output: ABM Outputs/Per-Run Results/all_batches_<tag>_summary_results.csv
            ABM Outputs/Per-Run Results/infectious_per_tick_by_run_<tag>.csv
    NOTE ON THE ORIGINAL AGENT LOGS: the original agent logs of the study runs were not kept,
    because each run's log was larger than 70 GB (893,834 agents x 1,200 hourly ticks). The
    files in ABM Outputs/ are the results of running these steps on the original logs.
    To show that the code works from the raw logs onwards, small mock agent logs with the
    same file names and columns are provided in ABM Outputs/Mock Runs/ (created by
    ABM Outputs/Mock Runs/make_mock_agent_logs.py; 300 agents, 3 runs per scenario). Run the
    whole workflow on them with the --mock option (see below). All mock results are written
    inside ABM Outputs/Mock Runs/ and do not reproduce the reported results.

STAGE 2  (compact per-run results -> files in ABM Outputs/<scenario folder>/)
    Uses the first 30 runs, ordered by run number, that are present in the Stage 1 output
    (if a run is missing, the next run number is used). The epidemic curves use the runs
    numbered 0-29, as in the original analysis.
        <summarized metrics>                              ever infected and cumulative cases per run
        all_batch_<tag>_metrics_summary_table.csv          min/mean/median/max/SD across runs
        logistic_regression_ever_infected_models_<tag>.csv one logistic regression per run
        logistic_regression_ever_infected_summary_statistics_<tag>.csv
        demographic_infection_rates_by_batch_<tag>.csv     % ever infected by group, per run
        demographic_infection_rate_summary_<tag>.csv       min/mean/median/max/SD across runs
        census_tract_batch_summary_<tag>.csv               tract results per run
        census_tract_batch_summary_statistics_<tag>.csv    tract results across runs
        <summary per tick>                                 % infectious per tick across runs
    The regressions, demographic rates and tract results need each agent's demographics and
    home census tract, from the agent-level synthetic population. It is derived from the
    Understanding America Study and cannot be shared, so it is NOT included in the
    repository. Without --mock, the script looks for it at
        Restricted Data/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv
    (a folder that researchers with access to the UAS data would create in the main
    repository folder). With --mock, this path is not used: the mock agents' demographics in
    ABM Outputs/Mock Runs/mock_agent_demographics.csv are used instead.

Run from the main repository folder, with no edits:
    python "ABM Outputs/process_abm_outputs.py" --mock     # whole workflow on the mock logs
                                                           #   (reads and writes inside
                                                           #   ABM Outputs/Mock Runs/)
    python "ABM Outputs/process_abm_outputs.py"            # whole workflow on the original logs
                                                           #   (not kept; see note above)

Requirements: Python 3, numpy, pandas, polars, pyarrow, statsmodels.
"""
import argparse
import re
from pathlib import Path

import pandas as pd
import polars as pl
import statsmodels.api as sm

# ---------------------------------------------------------------------------
# Settings (relative paths: run this script from the main repository folder)
# ---------------------------------------------------------------------------
RAW_DIR = Path("ABM/output")                         # raw agent logs from the ABM (not kept)
PER_RUN_DIR = Path("ABM Outputs/Per-Run Results")    # Stage 1 output
# Agent demographics and home tract: restricted (derived from UAS data) and NOT included in
# the repository. "Restricted Data/" is where researchers with access to the UAS data would
# place the file. Not used with --mock (replaced by the mock agents' demographics).
DEMOGRAPHIC_FILE = Path("Restricted Data/uas282_ACS2019_population_with_NHTS_trip_chains_"
                        "SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv")

N_RUNS = 30              # number of runs summarized per scenario
TOTAL_AGENTS = 893834    # agents in the synthetic population (denominator for % infectious)
TICKS_PER_DAY = 24       # one tick = one hour
DEMOGRAPHICS = ["age4", "income1", "race2", "male", "bach"]   # 65+, < $25,000, Black, male, bachelor's+

SCENARIOS = {
    "Baseline": {
        "folder": "ABM Outputs/Baseline (No Behavior)",
        "prefix": "NO_behavior_batch",
        "tag": "NO_behavior",
        "summarized_metrics": "all_batches_NO_behavior_summarized_metrics.csv",
        "per_tick": "no_behavior_summary_per_tick.csv",
    },
    "Uniform": {
        "folder": "ABM Outputs/Imposed Scenario",
        "prefix": "IMPOSED_vaccine_batch",
        "tag": "IMPOSED_vaccine",
        "summarized_metrics": "IMPOSED_vaccine_batch_summarized_metrics.csv",
        "per_tick": "IMPOSED_vaccine_batch_summary_per_tick.csv",
    },
    "Synthesized": {
        "folder": "ABM Outputs/Synthesized Scenario",
        "prefix": "SYNTHESIZED_vaccine_batch",
        "tag": "SYNTHESIZED_vaccine",
        "summarized_metrics": "SYNTHESIZED_vaccine_batch_summarized_metrics.csv",
        "per_tick": "SYNTHESIZED_vaccine_batch_summary_per_tick.csv",
    },
}


def batch_name(path, prefix):
    """Run label from a file name: '<prefix>' -> 'batch0', '<prefix>_12' -> 'batch12'."""
    return "batch0" if path.stem == prefix else f"batch{path.stem.split('_')[-1]}"


def run_number(path, prefix):
    return int(batch_name(path, prefix).replace("batch", ""))


def first_valid_batches(columns, require_events=True):
    """Run numbers that have an ever-infected column (and, if required, an infection-events
    column), sorted by run number; only the first N_RUNS are kept."""
    found = []
    for col in columns:
        match = re.match(r"batch(\d+)_ever_infected$", col)
        if match:
            num = int(match.group(1))
            if not require_events or f"batch{num}_infection_events" in columns:
                found.append(num)
    return sorted(found)[:N_RUNS]


def five_number_summary(df, label):
    """min, mean, median, max and SD of each column, one row per column."""
    out = df.agg(["min", "mean", "median", "max", "std"]).T.reset_index()
    out.columns = [label, "Min", "Mean", "Median", "Max", "Std"]
    return out


# ===========================================================================
# STAGE 1: raw agent logs -> compact per-run results
# ===========================================================================
def stage1(name, cfg):
    run_dir = RAW_DIR / cfg["prefix"]
    prefix = cfg["prefix"]
    if not run_dir.exists():
        print(f"[{name}] Stage 1 skipped: raw agent logs not found in {run_dir}")
        return
    PER_RUN_DIR.mkdir(parents=True, exist_ok=True)

    # 1a. Convert each run's CSV agent log to Parquet (skipped if the Parquet file exists)
    for csv_file in sorted(run_dir.glob(f"{prefix}*.csv")):
        parquet_file = csv_file.with_suffix(".parquet")
        if not parquet_file.exists():
            print(f"[{name}] Converting {csv_file.name} -> {parquet_file.name}")
            pl.scan_csv(csv_file).sink_parquet(parquet_file, compression="zstd", compression_level=15)

    parquet_files = sorted(run_dir.glob(f"{prefix}*.parquet"), key=lambda p: run_number(p, prefix))
    print(f"[{name}] Found {len(parquet_files)} runs")

    # 1b. Per agent and run: ever infected, and number of infection events.
    #     An agent is infected when it enters the "Exposed" state; a new infection event is a
    #     tick in which the agent is Exposed but was not Exposed at its previous tick.
    combined = None
    for parquet_file in parquet_files:
        batch = batch_name(parquet_file, prefix)
        print(f"[{name}] Per-agent infections: {parquet_file.name}")
        result = (
            pl.scan_parquet(parquet_file)
            .sort(["agent_id", "tick"])
            .with_columns((pl.col("disease_state") == "Exposed").alias("infected"))
            .with_columns(
                (pl.col("infected") & ~pl.col("infected").shift(1))
                .over("agent_id")
                .fill_null(False)
                .alias("new_infection")
            )
            .group_by("agent_id")
            .agg([
                pl.col("infected").max().cast(pl.Int8).alias(f"{batch}_ever_infected"),
                pl.col("new_infection").sum().alias(f"{batch}_infection_events"),
            ])
            .collect()
        )
        combined = result if combined is None else combined.join(result, on="agent_id", how="inner")
    out = PER_RUN_DIR / f"all_batches_{cfg['tag']}_summary_results.csv"
    combined.sort("agent_id").write_csv(out)
    print(f"[{name}] Saved {out}")

    # 1c. Per run: number of Infectious agents at each tick
    counts = {}
    for parquet_file in parquet_files:
        df = pd.read_parquet(parquet_file, columns=["tick", "agent_id", "disease_state"])
        counts[batch_name(parquet_file, prefix)] = (
            df[df["disease_state"] == "Infectious"].groupby("tick")["agent_id"].count()
        )
    wide = pd.DataFrame(counts)
    wide.index.name = "tick"
    out = PER_RUN_DIR / f"infectious_per_tick_by_run_{cfg['tag']}.csv"
    wide.to_csv(out)
    print(f"[{name}] Saved {out}")


# ===========================================================================
# STAGE 2: compact per-run results -> files in ABM Outputs/<scenario folder>/
# ===========================================================================
def stage2(name, cfg, demographics):
    tag, folder = cfg["tag"], Path(cfg["folder"])
    folder.mkdir(parents=True, exist_ok=True)
    results_file = PER_RUN_DIR / f"all_batches_{tag}_summary_results.csv"
    ticks_file = PER_RUN_DIR / f"infectious_per_tick_by_run_{tag}.csv"
    for path in (results_file, ticks_file):
        if not path.exists():
            raise FileNotFoundError(f"[{name}] {path} not found; run Stage 1 first.")

    results = pd.read_csv(results_file)
    n_agents = len(results)

    # --- Run-level metrics: ever infected and cumulative cases ---------------------------
    batches = first_valid_batches(results.columns, require_events=True)
    print(f"\n[{name}] Using {len(batches)} runs: {batches}")
    metrics = pd.DataFrame([{
        "Batch": f"batch{b}",
        "Ever Infected": results[f"batch{b}_ever_infected"].sum(),
        "Percent Ever Infected": results[f"batch{b}_ever_infected"].sum() / n_agents,
        "Cumulative Cases": results[f"batch{b}_infection_events"].sum(),
        "Rate": results[f"batch{b}_infection_events"].sum() / n_agents,
    } for b in batches])
    metrics.to_csv(folder / cfg["summarized_metrics"], index=False)
    five_number_summary(metrics.drop(columns="Batch"), "Metric").to_csv(
        folder / f"all_batch_{tag}_metrics_summary_table.csv", index=False)

    if demographics is not None:
        df = results.merge(demographics, on="agent_id", how="inner")

        # --- Logistic regression per run: ever infected ~ demographics ---------------------
        X = sm.add_constant(df[DEMOGRAPHICS])
        models = []
        for b in first_valid_batches(df.columns, require_events=False):
            y = df[f"batch{b}_ever_infected"]
            if y.nunique() < 2:                       # skip runs with only one outcome
                print(f"[{name}] Skipping batch{b} regression (only one outcome present)")
                continue
            fit = sm.Logit(y, X).fit(disp=False)
            models.append(pd.DataFrame({
                "Model": f"batch{b}_ever_infected", "Variable": fit.params.index,
                "Coefficient": fit.params.values, "Std_Error": fit.bse.values,
                "P_Value": fit.pvalues.values,
            }))
        models = pd.concat(models, ignore_index=True)
        models.to_csv(folder / f"logistic_regression_ever_infected_models_{tag}.csv", index=False)
        reg_summary = models.groupby("Variable")[["Coefficient", "Std_Error", "P_Value"]].agg(
            ["min", "mean", "median", "max", "std"])
        reg_summary.columns = [f"{stat}_{col}" for col, stat in reg_summary.columns]
        reg_summary.reset_index().to_csv(
            folder / f"logistic_regression_ever_infected_summary_statistics_{tag}.csv", index=False)

        # --- % ever infected by demographic group, per run ---------------------------------
        rows = []
        for b in first_valid_batches(df.columns, require_events=False):
            row = {"Batch": f"batch{b}"}
            for demo in DEMOGRAPHICS:
                in_group = df[demo] == 1
                row[f"{demo}_infection_rate"] = (
                    df.loc[in_group, f"batch{b}_ever_infected"].sum() / in_group.sum()
                    if in_group.sum() else None)
            rows.append(row)
        by_batch = pd.DataFrame(rows)
        by_batch.to_csv(folder / f"demographic_infection_rates_by_batch_{tag}.csv", index=False)
        five_number_summary(by_batch.drop(columns="Batch"), "Demographic").to_csv(
            folder / f"demographic_infection_rate_summary_{tag}.csv", index=False)

        # --- Census tract results, per run and across runs ---------------------------------
        by_tract = df.groupby("census_tract")
        total_agents = by_tract.size().rename("total_agents")
        columns = [total_agents]
        for b in batches:
            ever = by_tract[f"batch{b}_ever_infected"].sum().rename(f"batch{b}_total_ever_infected")
            cases = by_tract[f"batch{b}_infection_events"].sum().rename(f"batch{b}_cumulative_cases")
            columns += [ever, cases,
                        (ever / total_agents).rename(f"batch{b}_pct_ever_infected"),
                        (cases / total_agents).rename(f"batch{b}_infection_rate")]
        tract = pd.concat(columns, axis=1).copy().reset_index()   # copy() consolidates memory
        tract.to_csv(folder / f"census_tract_batch_summary_{tag}.csv", index=False)

        stats = {"census_tract": tract["census_tract"], "total_agents": tract["total_agents"]}
        for measure in ("pct_ever_infected", "infection_rate"):
            cols = tract[[f"batch{b}_{measure}" for b in batches]]
            stats[f"{measure}_min"] = cols.min(axis=1)
            stats[f"{measure}_mean"] = cols.mean(axis=1)
            stats[f"{measure}_median"] = cols.median(axis=1)
            stats[f"{measure}_max"] = cols.max(axis=1)
            stats[f"{measure}_std"] = cols.std(axis=1)
        stats = pd.DataFrame(stats)
        stats.to_csv(folder / f"census_tract_batch_summary_statistics_{tag}.csv", index=False)

    # --- Epidemic curve: % of agents infectious at each tick, averaged across runs.
    #     As in the original analysis, the curves use the run files numbered 0-29
    counts = pd.read_csv(ticks_file, index_col="tick")
    runs = [f"batch{i}" for i in range(N_RUNS) if f"batch{i}" in counts.columns]
    missing = [i for i in range(N_RUNS) if f"batch{i}" not in counts.columns]
    if missing and len(missing) <= 5:
        print(f"[{name}] Epidemic curve: runs {missing} not found and skipped")
    elif missing:
        print(f"[{name}] Epidemic curve: {len(missing)} of runs 0-{N_RUNS - 1} not found and skipped")
    print(f"[{name}] Epidemic curve uses {len(runs)} runs (run numbers 0-{N_RUNS - 1})")
    wide = (counts[runs] / TOTAL_AGENTS * 100).fillna(0)
    per_tick = pd.DataFrame({
        "mean_pct_infectious": wide.mean(axis=1),
        "median_pct_infectious": wide.median(axis=1),
        "q25": wide.quantile(0.25, axis=1),
        "q75": wide.quantile(0.75, axis=1),
    })
    per_tick["days"] = per_tick.index / TICKS_PER_DAY
    per_tick.to_csv(folder / cfg["per_tick"], index_label="tick")
    print(f"[{name}] Saved all outputs to {folder}")


# ===========================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create the ABM Outputs files from the ABM runs.")
    parser.add_argument("--stage", choices=["1", "2", "all"], default="all")
    parser.add_argument("--mock", action="store_true",
                        help="run on the mock agent logs in ABM Outputs/Mock Runs/ and write the "
                             "results there")
    args = parser.parse_args()

    if args.mock:
        # Mock logs: read from ABM Outputs/Mock Runs/<prefix>/, use the mock agents'
        # demographics, and write every output inside ABM Outputs/Mock Runs/, so the study
        # results in the scenario folders of ABM Outputs/ are never overwritten:
        #   Mock Runs/Per-Run Results/            Stage 1 output
        #   Mock Runs/Baseline (No Behavior)/ ... Stage 2 output, same file names as the study
        RAW_DIR = Path("ABM Outputs/Mock Runs")
        PER_RUN_DIR = RAW_DIR / "Per-Run Results"
        DEMOGRAPHIC_FILE = RAW_DIR / "mock_agent_demographics.csv"
        TOTAL_AGENTS = len(pd.read_csv(DEMOGRAPHIC_FILE))
        for settings in SCENARIOS.values():
            settings["folder"] = settings["folder"].replace("ABM Outputs", "ABM Outputs/Mock Runs")
        print(f"MOCK RUN: {TOTAL_AGENTS} mock agents; results will NOT match the paper.\n")
    elif not RAW_DIR.exists() and not PER_RUN_DIR.exists():
        # The study's agent logs were not kept (> 70 GB per run), so there is nothing to
        # process; the results of processing them are the files in ABM Outputs/.
        print("No agent logs found in ABM/output/ and no per-run results in "
              "ABM Outputs/Per-Run Results/.\n"
              "The agent logs of the study runs were not kept (each was larger than 70 GB); the "
              "files in the scenario folders of ABM Outputs/ are the results of processing them.\n"
              "To run every step of this script, use the mock agent logs:\n"
              '    python "ABM Outputs/process_abm_outputs.py" --mock')
        raise SystemExit(0)

    if args.stage in ("1", "all"):
        for scenario, settings in SCENARIOS.items():
            stage1(scenario, settings)

    if args.stage in ("2", "all"):
        if DEMOGRAPHIC_FILE.exists():
            demo = pd.read_csv(DEMOGRAPHIC_FILE, usecols=["agent_id", "census_tract"] + DEMOGRAPHICS)
        else:
            demo = None
            print(f"\n{DEMOGRAPHIC_FILE} not found (restricted UAS-derived data, not included in "
                  f"the repository). Regression, demographic and census tract files are skipped; "
                  f"all other files are produced. Use --mock to run every step on the mock data.")
        for scenario, settings in SCENARIOS.items():
            stage2(scenario, settings, demo)
