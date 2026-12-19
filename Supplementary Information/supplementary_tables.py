"""
Supplementary Tables S1-S11.

Recreates every table in the Supplementary Information from the input data and model
outputs, prints each table, and saves it as a CSV file.

    S1   UAS survey sample: demographics and vaccination intention     (restricted data)
    S2   ACS tract-level demographics used as constraints
    S3   Synthetic population: demographics and % vaccinated           (restricted data)
    S4   Synthetic population: mobility (trip chains)                  (restricted data)
    S5   Goodness of fit of the synthetic population                   (demographic rows:
                                                                       restricted data)
    S6   Epidemic summary metrics
    S7   Logistic regression: vaccination ~ demographics               (restricted data)
    S8   % ever infected by demographic group
    S9   Logistic regression: ever infected ~ demographics
    S10  Tract-level % vaccinated
    S11  Tract-level infection outcomes

Tables marked "restricted data" need agent- or respondent-level files with demographics
derived from the Understanding America Study (UAS), which cannot be shared. The shared ABM
input populations (ABM/input/, read directly from the zips; agent tract and vaccination
status only) are used for the vaccination rows of Table S5 and for Table S10. The
restricted files are expected in the `Restricted Data/` folder. If they are missing, the
script skips those tables, says which file is needed, and still produces all other tables.

With --mock, the restricted files are replaced by mock versions with the same columns and
random values, so every table can be produced (the restricted tables will NOT match the
paper):
    synthetic population/Input Data/uas282_mocked_survey_data.xlsx        (Table S1)
    synthetic population/uas282_mocked_synthetic_population_demographics.zip
        (Tables S3, S4, S7 and the demographic rows of Table S5; made by
         synthetic population/make_mock_demographic_population.R and zipped)
Mock tables are saved in a separate folder so they never overwrite the study tables.

Run from the main repository folder, with no edits:
    python "Supplementary Information/supplementary_tables.py"           # study tables
    python "Supplementary Information/supplementary_tables.py" --mock    # with mock data

Outputs:
    Supplementary Information/Tables/tableS1.csv ... tableS11.csv
    Supplementary Information/Mock Tables/tableS1.csv ... tableS11.csv   (--mock)

Requirements: Python 3, numpy, pandas, openpyxl, scipy, statsmodels.
"""
import argparse
import ast
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy.stats import pearsonr

# ---------------------------------------------------------------------------
# Paths (relative): run this script from the main repository folder.
# ---------------------------------------------------------------------------
ABM = "ABM Outputs"
SCENARIOS = {  # name -> (folder, file tag); "Imposed" = uniform scenario
    "Baseline": ("Baseline (No Behavior)", "NO_behavior"),
    "Uniform": ("Imposed Scenario", "IMPOSED_vaccine"),
    "Synthesized": ("Synthesized Scenario", "SYNTHESIZED_vaccine"),
}
SUMMARIZED = {
    "Baseline": f"{ABM}/Baseline (No Behavior)/all_batches_NO_behavior_summarized_metrics.csv",
    "Uniform": f"{ABM}/Imposed Scenario/IMPOSED_vaccine_batch_summarized_metrics.csv",
    "Synthesized": f"{ABM}/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summarized_metrics.csv",
}
PER_TICK = {
    "Baseline": f"{ABM}/Baseline (No Behavior)/no_behavior_summary_per_tick.csv",
    "Uniform": f"{ABM}/Imposed Scenario/IMPOSED_vaccine_batch_summary_per_tick.csv",
    "Synthesized": f"{ABM}/Synthesized Scenario/SYNTHESIZED_vaccine_batch_summary_per_tick.csv",
}
ACS_FILE = "synthetic population/Input Data/FAIRFAX_census_tract_ACS_19FY_cleaned.xlsx"
# ABM input populations (shared): one row per agent with agent_id, nhts_id, agent_type,
# census_tract, trip_chain and vaccinated (no demographics)
# Shared ABM input populations (one row per agent; read directly from the zips)
ABM_INPUT = {
    "uniform": "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_IMPOSED_vaccine_behavior.zip",
    "synthesized": "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.zip",
}

# Restricted (UAS-derived) files: NOT included in the repository. "Restricted Data/" is where
# researchers with access to the UAS data would place them. With --mock they are replaced by
# the mock files below and these paths are not used.
UAS_FILE = "Restricted Data/uas282_edited4IPF_for_syn_pops.xlsx"
# Agent-level synthetic population with demographics (and home, work and school IDs)
POP_SYNTH = ("Restricted Data/uas282_ACS2019_population_with_NHTS_trip_chains_"
             "SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv")

# Mock versions of the restricted files (used with --mock)
MOCK_UAS_FILE = "synthetic population/Input Data/uas282_mocked_survey_data.xlsx"
MOCK_POP_SYNTH = "synthetic population/uas282_mocked_synthetic_population_demographics.zip"  # read directly from the zip
# Observed COVID-19 vaccination by census tract (Virginia Department of Health; shared)
VDH_FILE = "Observed Data/Census_Tract_VA_Vaccine_Data.xlsx"
VDH_SHEET = "Fully Vax % as of 12-31-21"      # fully vaccinated as of 31 December 2021

OUT = Path("Supplementary Information/Tables")
OUT.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Demographic categories (column names used in the UAS, ACS and population files)
# ---------------------------------------------------------------------------
GROUPS = {
    "Gender": [("male", "Male"), ("female", "Female")],
    "Race/ethnicity": [("race1", "White"), ("race2", "Black"), ("race3", "Hispanic"), ("race4", "Other")],
    "Age (years)": [("age1", "18–29"), ("age2", "30–49"), ("age3", "50–64"), ("age4", "65+")],
    "Education": [("bach", "Bachelor's degree or higher"), ("n_bach", "Less than bachelor's degree")],
    "Household income": [("income1", "< $25,000"), ("income2", "$25,000–$49,999"),
                         ("income3", "$50,000–$99,999"), ("income4", "≥ $100,000")],
}
ALL_VARS = [v for cats in GROUPS.values() for v, _ in cats]
# Variables in the logistic regression models (Tables S7 and S9)
MODEL_VARS = {"age4": "Aged 65+", "income1": "Income < $25,000", "race2": "Black",
              "male": "Male", "bach": "Bachelor's Degree or higher"}


def save(table, name, title):
    """Print a table and save it as a CSV file."""
    table.to_csv(OUT / f"{name}.csv")
    print(f"\n{'=' * 80}\n{title}\n{'-' * 80}")
    print(table.to_string())
    print(f"Saved {OUT / name}.csv")


def missing(paths, name):
    """Return True (and explain) if any required input file is missing."""
    gone = [p for p in paths if not Path(p).exists()]
    if gone:
        print(f"\n{'=' * 80}\n{name}: SKIPPED. Required restricted file(s) not found:")
        for p in gone:
            print(f"    {p}")
    return bool(gone)


def load_abm_inputs():
    """Shared ABM input populations: each agent's home census tract and its vaccination
    status under the uniform and synthesized approaches."""
    out = None
    for name, path in ABM_INPUT.items():
        df = pd.read_csv(path, usecols=["agent_id", "census_tract", "vaccinated"])
        df = df.rename(columns={"vaccinated": f"vax_{name}"})
        out = df if out is None else out.merge(df.drop(columns="census_tract"), on="agent_id")
    print(f"\nLoaded ABM input populations: {len(out):,} agents")
    return out


def tract_vaccination(abm):
    """Agents and agents vaccinated in each census tract under each approach."""
    g = abm.groupby("census_tract")
    tv = pd.DataFrame({"n_agents": g.size(),
                       "n_vaccinated_uniform": g["vax_uniform"].sum(),
                       "n_vaccinated_synthesized": g["vax_synthesized"].sum()})
    # % of each tract's agents vaccinated under each approach
    for name in ("uniform", "synthesized"):
        tv[f"vax_{name}"] = 100 * tv[f"n_vaccinated_{name}"] / tv["n_agents"]
    print(f"Tract vaccination: {len(tv)} tracts, {tv['n_agents'].sum():,} agents")
    return tv


def load_population(abm):
    """Restricted agent-level synthetic population (demographics, trip chains, home, work and
    school IDs), joined to the vaccination status of each approach from the ABM inputs."""
    cols = ["agent_id", "home_id", "work_id", "school_id", "trip_chain", "count_trips"] + ALL_VARS
    pop = pd.read_csv(POP_SYNTH, usecols=cols).merge(abm, on="agent_id", how="inner")
    print(f"Loaded synthetic population with demographics: {len(pop):,} agents")
    return pop


def study_acs(tracts):
    """ACS tract counts for the study-area tracts."""
    acs = pd.read_excel(ACS_FILE)
    return acs[acs["GEOID"].isin(tracts)].set_index("GEOID")


# ===========================================================================
# Table S1. UAS survey sample
# ===========================================================================
def table_s1():
    if missing([UAS_FILE], "Table S1"):
        return
    uas = pd.read_excel(UAS_FILE, usecols=ALL_VARS + ["vaccine"])  # vaccine = 1 if somewhat/very likely
    rows = [("", "All", len(uas), 100.0, 100 * uas["vaccine"].mean())]
    for group, cats in GROUPS.items():
        for var, label in cats:
            sub = uas[uas[var] == 1]
            rows.append((group, label, len(sub), 100 * len(sub) / len(uas), 100 * sub["vaccine"].mean()))
    t = pd.DataFrame(rows, columns=["Group", "Demographic group", "n", "% of sample", "% likely to vaccinate"])
    save(t.set_index(["Group", "Demographic group"]).round(1), "tableS1",
         "Table S1. UAS survey 282 sample (unweighted)")


# ===========================================================================
# Table S2. ACS tract-level demographics (percentages of adults within each tract)
# ===========================================================================
def table_s2(tracts):
    acs = study_acs(tracts)
    rows = [("", "Adults per tract (count)", acs["total_pop_18o"].mean(), acs["total_pop_18o"].std(),
             acs["total_pop_18o"].min(), acs["total_pop_18o"].max())]
    for group, cats in GROUPS.items():
        total = acs[[v for v, _ in cats]].sum(axis=1).replace(0, np.nan)
        for var, label in cats:
            pct = 100 * acs[var] / total
            rows.append((group, label, pct.mean(), pct.std(), pct.min(), pct.max()))
    t = pd.DataFrame(rows, columns=["Group", "Demographic group", "Mean", "SD", "Minimum", "Maximum"])
    save(t.set_index(["Group", "Demographic group"]).round(1), "tableS2",
         f"Table S2. ACS 2015–2019 tract demographics ({len(acs)} tracts)")


# ===========================================================================
# Table S3. Synthetic population composition and % vaccinated
# ===========================================================================
def table_s3(pop):
    rows = [("", "All agents", 100.0, 100 * pop["vax_uniform"].mean(), 100 * pop["vax_synthesized"].mean())]
    for group, cats in GROUPS.items():
        for var, label in cats:
            sub = pop[pop[var] == 1]
            rows.append((group, label, 100 * len(sub) / len(pop),
                         100 * sub["vax_uniform"].mean(), 100 * sub["vax_synthesized"].mean()))
    t = pd.DataFrame(rows, columns=["Group", "Demographic group", "% of population",
                                    "% vaccinated (Uniform)", "% vaccinated (Synthesized)"])
    save(t.set_index(["Group", "Demographic group"]).round(1), "tableS3",
         f"Table S3. Synthetic population ({len(pop):,} agents)")


# ===========================================================================
# Table S4. Mobility: trips classified by destination
# ===========================================================================
def table_s4(pop):
    # Each trip chain is a list of destinations. Numbers are building IDs (the agent's home,
    # work or school); text entries are activity types chosen during the simulation.
    chains = pop["trip_chain"].map(ast.literal_eval)
    trips = pd.DataFrame({"agent": np.repeat(pop.index.to_numpy(), chains.str.len()),
                          "dest": [d for chain in chains for d in chain]})
    trips["home"] = np.repeat(pop["home_id"].to_numpy(), chains.str.len())
    trips["work"] = np.repeat(pop["work_id"].to_numpy(), chains.str.len())
    trips["school"] = np.repeat(pop["school_id"].to_numpy(), chains.str.len())
    is_num = trips["dest"].map(lambda d: not isinstance(d, str))
    dest_num = pd.to_numeric(trips["dest"].where(is_num), errors="coerce")
    trips["type"] = trips["dest"].where(~is_num, "unclassified")
    trips.loc[is_num & (dest_num == trips["school"]), "type"] = "school"
    trips.loc[is_num & (dest_num == trips["work"]), "type"] = "work"
    trips.loc[is_num & (dest_num == trips["home"]), "type"] = "home"

    n_trips = chains.str.len()
    rows = [("Trips per agent, mean (SD)", f"{n_trips.mean():.2f} ({n_trips.std():.2f})", ""),
            ("Trips per agent, median (range)", f"{n_trips.median():.0f} ({n_trips.min()}–{n_trips.max()})", "")]
    pct_trips = 100 * trips["type"].value_counts(normalize=True)
    pct_agents = 100 * trips.groupby("type")["agent"].nunique() / len(pop)
    for dest in pct_trips.index:
        if dest == "unclassified" and pct_trips[dest] == 0:
            continue                                     # every trip was classified
        rows.append((f"Destination: {dest.capitalize()}", f"{pct_trips[dest]:.1f}", f"{pct_agents[dest]:.1f}"))
    t = pd.DataFrame(rows, columns=["Characteristic", "% of trips", "% of agents"]).set_index("Characteristic")
    save(t, "tableS4", f"Table S4. Mobility ({len(pop):,} agents; {len(trips):,} trips)")


# ===========================================================================
# Table S5. Goodness of fit
# Demographics: synthetic tract counts vs. ACS tract counts (261 tracts).
#   Benchmark/Synthetic % = share of the total; r = Pearson correlation of tract
#   percentages; SRMSE = sqrt(mean((ACS count - synthetic count)^2)) / mean(ACS count).
# Vaccination: synthetic tract % vaccinated vs. observed tract % fully vaccinated (VDH,
#   31 December 2021; 260 tracts with data). Observed percentages above 100% (more
#   vaccinations recorded than residents, in 2 study-area tracts) are capped at 100%, and
#   tracts with no residents are set to 0%. SRMSE is calculated on percentages.
# ===========================================================================
def srmse(observed, estimated):
    return np.sqrt(((observed - estimated) ** 2).mean()) / observed.mean()


def table_s5(pop, tv):
    """Demographic rows need the restricted population (pop); if it is None they are
    skipped. Vaccination rows use the tract-level vaccination summary (tv)."""
    rows = []
    if pop is not None:
        rows += s5_demographic_rows(pop)
    rows += s5_vaccination_rows(tv)
    t = pd.DataFrame(rows, columns=["Group", "Variable", "Benchmark (%)", "Synthetic (%)", "r", "SRMSE"])
    t = t.set_index(["Group", "Variable"])
    t[["Benchmark (%)", "Synthetic (%)"]] = t[["Benchmark (%)", "Synthetic (%)"]].round(1)
    t[["r", "SRMSE"]] = t[["r", "SRMSE"]].round(3)
    title = "Table S5. Goodness of fit of the synthetic population"
    save(t, "tableS5", title if pop is not None else title + " (vaccination rows only)")


def s5_demographic_rows(pop):
    syn = pop.groupby("census_tract")[ALL_VARS].sum()
    n_agents = pop.groupby("census_tract").size()
    acs = study_acs(syn.index).loc[syn.index]
    rows = []
    for group, cats in GROUPS.items():
        cols = [v for v, _ in cats]
        for var, label in cats:
            obs, est = acs[var].astype(float), syn[var].astype(float)
            obs_pct, est_pct = obs / acs[cols].sum(axis=1), est / n_agents
            ok = obs_pct.notna()
            rows.append((group, label, 100 * obs.sum() / acs[cols].sum().sum(), 100 * est.sum() / len(pop),
                         pearsonr(obs_pct[ok], est_pct[ok])[0], srmse(obs, est)))
    return rows


def s5_vaccination_rows(tv):
    rows = []
    if not missing([VDH_FILE], "Table S5 (vaccination rows)"):
        # VDH sheet: two title rows, then CensusTract, Geographic Area Name,
        # Fully Vax Count, Total Population (2020 ACS), Fully Vax Percent
        vdh = pd.read_excel(VDH_FILE, sheet_name=VDH_SHEET, header=2).iloc[:, 2:]
        vdh.columns = ["ID", "Name", "vax_count", "population", "vax_pct"]
        vdh = vdh.dropna(subset=["ID"]).astype({"ID": "int64"}).set_index("ID")
        vdh["vax_pct_capped"] = (vdh["vax_count"] / vdh["population"].replace(0, np.nan)
                                 ).clip(upper=1).fillna(0)
        vacc = tv[["vax_synthesized", "vax_uniform"]]             # % vaccinated by tract
        d = vacc.join(vdh[["vax_count", "population", "vax_pct_capped"]], how="inner")
        d = d.dropna(subset=["vax_pct_capped"])
        observed = 100 * d["vax_pct_capped"]
        benchmark = 100 * d["vax_count"].sum() / d["population"].sum()
        print(f"\nVaccination comparison: {len(d)} tracts with observed data")
        for col, label in (("vax_synthesized", "Yes (Synthesized)"), ("vax_uniform", "Yes (Uniform)")):
            overall = 100 * tv[col.replace("vax_", "n_vaccinated_")].sum() / tv["n_agents"].sum()
            rows.append(("Vaccination", label, benchmark, overall,
                         pearsonr(observed, d[col])[0], srmse(observed, d[col])))
    return rows


# ===========================================================================
# Table S6. Epidemic summary metrics (30 runs per scenario)
# ===========================================================================
def table_s6():
    cols = {}
    for name in SCENARIOS:
        runs = pd.read_csv(SUMMARIZED[name])           # one row per run
        tick = pd.read_csv(PER_TICK[name])             # one row per hourly time step
        fmt = lambda col, f: f"{runs[col].mean():{f}} ({runs[col].std():{f.replace(',', '')}})"
        peak = tick.loc[tick["mean_pct_infectious"].idxmax()]
        end = tick.iloc[-1]                            # last time step = day 50
        # Second epidemic wave: highest point after the first wave has ended (day 25)
        later = tick[tick["days"] > 25]
        second = later.loc[later["mean_pct_infectious"].idxmax()]
        has_second = second["mean_pct_infectious"] > later["mean_pct_infectious"].iloc[0] * 1.5
        iqr = lambda r: f"{r['mean_pct_infectious']:.2f} [{r['q25']:.2f}–{r['q75']:.2f}]"
        cols[name] = {
            "Agents ever infected, n": f"{runs['Ever Infected'].mean():,.0f} ({runs['Ever Infected'].std():,.0f})",
            "Agents ever infected, %": f"{100 * runs['Percent Ever Infected'].mean():.2f} "
                                       f"({100 * runs['Percent Ever Infected'].std():.2f})",
            "Cumulative cases, n": f"{runs['Cumulative Cases'].mean():,.0f} ({runs['Cumulative Cases'].std():,.0f})",
            "Cumulative cases per agent": f"{runs['Rate'].mean():.3f} ({runs['Rate'].std():.3f})",
            "Peak % infectious": iqr(peak),
            "Day of peak": f"{peak['days']:.1f}",
            "Second peak % infectious": iqr(second) if has_second else "–",
            "Day of second peak": f"{second['days']:.1f}" if has_second else "–",
            "% infectious at day 50": iqr(end),
        }
    t = pd.DataFrame(cols)
    t.index.name = "Metric"
    save(t, "tableS6", "Table S6. Epidemic summary metrics (mean (SD) across runs; [IQR] across runs)")


# ===========================================================================
# Table S7. Logistic regression: vaccination ~ demographics (agent level)
# ===========================================================================
def table_s7(pop):
    formula_rhs = " + ".join(MODEL_VARS)
    cols = {}
    for col, label in (("vax_uniform", "Uniform"), ("vax_synthesized", "Synthesized")):
        fit = smf.logit(f"{col} ~ {formula_rhs}", data=pop).fit(disp=0)
        cols[label] = {("Intercept" if k == "Intercept" else MODEL_VARS[k]):
                       f"{fit.params[k]:.3f}{'*' if fit.pvalues[k] < 0.05 else ''}" for k in fit.params.index}
    t = pd.DataFrame(cols)
    t.index.name = "Demographic group"
    save(t, "tableS7", "Table S7. Logistic regression of vaccination status (* p < 0.05)")


# ===========================================================================
# Table S8. % ever infected by demographic group (mean (SD) across 30 runs)
# ===========================================================================
def table_s8():
    cols = {}
    for name, (folder, tag) in SCENARIOS.items():
        d = pd.read_csv(f"{ABM}/{folder}/demographic_infection_rate_summary_{tag}.csv")
        d["var"] = d["Demographic"].str.replace("_infection_rate", "", regex=False)
        d = d.set_index("var")
        cols[name] = {MODEL_VARS[v]: f"{100 * d.loc[v, 'Mean']:.2f} ({100 * d.loc[v, 'Std']:.2f})"
                      for v in ("age4", "income1", "race2", "male", "bach")}
    t = pd.DataFrame(cols)
    t.index.name = "Demographic group"
    save(t, "tableS8", "Table S8. % ever infected by demographic group, mean (SD)")


# ===========================================================================
# Table S9. Logistic regression: ever infected ~ demographics (30 per-run models)
# ===========================================================================
def table_s9():
    labels = {"const": "Intercept", **MODEL_VARS}
    order = ["const", "age4", "bach", "income1", "male", "race2"]
    t = pd.DataFrame(index=[labels[v] for v in order])
    for name, (folder, tag) in SCENARIOS.items():
        d = pd.read_csv(f"{ABM}/{folder}/logistic_regression_ever_infected_models_{tag}.csv")
        n_runs = d["Model"].nunique()
        g = d.groupby("Variable")
        beta, sd = g["Coefficient"].mean(), g["Coefficient"].std()
        n_sig = g["P_Value"].apply(lambda p: int((p < 0.05).sum()))
        t[f"{name} β (SD)"] = [f"{beta[v]:.3f} ({'<0.01' if sd[v] < 0.005 else f'{sd[v]:.2f}'})" for v in order]
        t[f"{name} p (%)"] = [f"{n_sig[v]} ({100 * n_sig[v] / n_runs:.2f})" for v in order]
    t.index.name = "Demographic group"
    save(t, "tableS9", "Table S9. Logistic regression of ever infected across runs "
                       "(β = mean coefficient; p = runs with p < 0.05)")


# ===========================================================================
# Tables S10 and S11. Tract-level vaccination and infection outcomes
# ===========================================================================
def describe(values):
    q = values.quantile([0.25, 0.5, 0.75])
    return {"Mean": values.mean(), "SD": values.std(), "Min": values.min(), "P25": q[0.25],
            "Median": q[0.5], "P75": q[0.75], "Max": values.max()}


def tables_s10_s11(tv):
    # % of each tract's agents vaccinated under each approach
    vacc = tv[["vax_uniform", "vax_synthesized"]]
    t10 = pd.DataFrame({"Uniform": describe(vacc["vax_uniform"]),
                        "Synthesized": describe(vacc["vax_synthesized"])}).T.round(1)
    t10.index.name = "Approach"
    save(t10, "tableS10", f"Table S10. Tract-level % vaccinated ({len(vacc)} tracts)")

    tract = {}
    for name in ("Uniform", "Synthesized"):
        folder, tag = SCENARIOS[name]
        tract[name] = pd.read_csv(f"{ABM}/{folder}/census_tract_batch_summary_statistics_{tag}.csv"
                                  ).set_index("census_tract")
    pct = {k: 100 * v["pct_ever_infected_mean"] for k, v in tract.items()}
    rate = {k: v["infection_rate_mean"] for k, v in tract.items()}   # cumulative cases per agent
    diff = pct["Synthesized"] - pct["Uniform"].reindex(pct["Synthesized"].index)
    rows = {
        ("Agents ever infected (%)", "Uniform"): describe(pct["Uniform"]),
        ("Agents ever infected (%)", "Synthesized"): describe(pct["Synthesized"]),
        ("Cumulative cases per agent", "Uniform"): describe(rate["Uniform"]),
        ("Cumulative cases per agent", "Synthesized"): describe(rate["Synthesized"]),
        ("Difference in agents ever infected (pp)", "Synthesized − Uniform"): describe(diff),
    }
    t11 = pd.DataFrame(rows).T
    t11.index.names = ["Outcome", "Approach"]
    decimals = [1, 1, 3, 3, 1]                       # decimal places for each row
    t11 = t11.astype(object)
    for (idx, row), d in zip(t11.iterrows(), decimals):
        t11.loc[idx] = [f"{x:.{d}f}" for x in row]
    save(t11, "tableS11", f"Table S11. Tract-level infection outcomes ({len(diff)} tracts)")

    small = tract["Uniform"]["total_agents"] < 10
    print("Tracts with fewer than 10 agents:", list(tract["Uniform"].index[small]))
    for name in ("Uniform", "Synthesized"):
        print(f"  Minimum % ever infected excluding them ({name}): {pct[name][~small].min():.1f}")


# ===========================================================================
# Run all tables
# ===========================================================================
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recreate Supplementary Tables S1-S11.")
    parser.add_argument("--mock", action="store_true",
                        help="use the mock survey and mock demographic population in place of "
                             "the restricted files; save to Supplementary Information/Mock Tables")
    mock = parser.parse_args().mock
    if mock:
        UAS_FILE, POP_SYNTH = MOCK_UAS_FILE, MOCK_POP_SYNTH
        OUT = Path("Supplementary Information/Mock Tables")
        OUT.mkdir(parents=True, exist_ok=True)
        print("MOCK DATA: Tables S1, S3, S4, S7 and the demographic rows of S5 will NOT match the paper.\n")

    abm_inputs = load_abm_inputs()                             # shared (agent level)
    tv = tract_vaccination(abm_inputs)                         # tract level
    study_tracts = tv.index.unique()                           # the 261 study-area tracts

    table_s1()
    table_s2(study_tracts)
    population = None
    if not missing([POP_SYNTH], "Tables S3, S4, S7 and the demographic rows of Table S5"):
        population = load_population(abm_inputs)
        table_s3(population)
        table_s4(population)
        table_s7(population)
    table_s5(population, tv)
    table_s6()
    table_s8()
    table_s9()
    tables_s10_s11(tv)
