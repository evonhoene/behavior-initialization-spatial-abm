# Initializing Health Behaviors in Spatial Agent-Based Models of Disease Spread

Code, data and model outputs for a study of how two approaches to initializing vaccination behavior (uniform assignment and joint-distribution population synthesis) affect demographic and spatial patterns of infection in a spatial agent-based model (ABM).

> **Note for reviewers:** This repository accompanies a manuscript under double-anonymized peer review. Author-identifying information has been omitted and will be added after review.

Every figure, table and reported value in the paper and its Supplementary Information can be reproduced with the code in this repository. Step-by-step instructions for each one are in **[Reproducibility Notes.docx](Reproducibility%20Notes.docx)**.

---

## Contents

1. [Overview](#1-overview)
2. [Quick start](#2-quick-start)
3. [Repository structure](#3-repository-structure)
4. [Workflow](#4-workflow)
5. [Data availability](#5-data-availability)
6. [Reproducibility notes](#6-reproducibility-notes)
7. [Requirements](#7-requirements)
8. [Citation](#8-citation)

---

## 1. Overview

Using Fairfax County and the City of Fairfax, Virginia, as a case study, two ways of assigning vaccination to a synthetic population of 893,834 adults are compared:

- **Uniform assignment:** 70% of agents are vaccinated at random, regardless of their demographic characteristics or location.
- **Synthesized assignment (joint-distribution population synthesis):** each agent's vaccination intention is carried over from the survey respondent it was synthesized from during iterative proportional fitting (IPF), keeping the relationships between vaccination, demographics and geography.

Both populations have the same demographics, homes and daily mobility; only vaccination differs. A baseline scenario without vaccination is included for comparison. Each scenario was run 30 times in the same spatial ABM.

The analyses examine population-wide epidemic dynamics, differences in infection across demographic groups, census tract-level patterns of vaccination and infection, and how the simulated spatial patterns compare with observed COVID-19 case rates.

---

## 2. Quick start

Run every script **from the main repository folder**; all paths are relative, so nothing needs to be edited.

**1. Unzip** these files in place (they are zipped because of GitHub's file size limit):

- `ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_*_vaccine_behavior.zip` (three populations; needed only to run the ABM, as the other scripts read the zips directly) → `ABM/input/`
- `ABM Outputs/Mock Runs.zip` → `ABM Outputs/`

**2. Install** the Python and R packages listed in [Requirements](#7-requirements).

**3. Reproduce the results** from the included model outputs:

```bash
python "Figures/Figure 4/fig4_epidemic_curves.py"                  # Figures 1, 4-9: one script per folder
python "Tables/Table 1/table1_ever_infected.py"                     # Table 1
python "Supplementary Information/supplementary_tables.py"          # Tables S1-S11 (restricted tables skipped)
python "Supplementary Information/supplementary_tables.py" --mock   # Tables S1-S11 with mock data
```

Each figure script saves the figure in its own folder; the scripts for Figures 4–9 also print the values reported in the paper.

---

## 3. Repository structure

```
.
├── README.md
├── Reproducibility Notes.docx     # step-by-step instructions for every figure, table and value
├── synthetic population/          # IPF population synthesis and uniform vaccination (R)
│   ├── Spatial Demographic Data/  #   ACS 2015–2019 tables downloaded from data.census.gov (zipped)
│   ├── Input Data/                #   ACS tract constraints for the study area; mock UAS survey data
│   ├── spatial_aggregate_ipf_data_processing.R
│   ├── population_synthesis.R
│   ├── imposing_behavior.R
│   ├── make_mock_uas_survey.R
│   ├── make_mock_demographic_population.R
│   └── uas282_mocked_synthetic_population_demographics.zip
├── Mobility Assignment/           # NHTS trip chains, homes, schools, workplaces, dwell times (R)
│   ├── Mobility Data/             #   NHTS, buildings, LODES, mock schools dictionary
│   ├── assigning_mobility.R
│   └── dwell_times.R
├── ABM/                           # spatial ABM (Python, Repast4Py)
│   ├── main_abm_model.py
│   ├── human_agent/
│   ├── config/                    #   one configuration file per scenario
│   ├── run_batch.slurm
│   ├── input/                     #   ABM input populations, buildings, dwell times, mock destinations
│   └── README.md
├── ABM Outputs/                   # post-processed results of the 30 runs per scenario
│   ├── Baseline (No Behavior)/
│   ├── Imposed Scenario/          #   "IMPOSED" = uniform assignment
│   ├── Synthesized Scenario/
│   ├── Mock Runs.zip              #   mock agent logs and their post-processed results
│   └── process_abm_outputs.py
├── Figures/                       # one folder per figure (Figure 1 ... Figure 9)
├── Tables/                        # Table 1
├── Supplementary Information/     # Supplementary Information PDF and supplementary_tables.py
├── Observed Data/                 # observed case rates, VDH vaccination data, CDC/ATSDR SVI
└── Spatial Data/                  # 2010 census tract boundaries
```

---

## 4. Workflow

| Step | Script | Output |
|---|---|---|
| 1. Census constraints | `synthetic population/spatial_aggregate_ipf_data_processing.R` | Tract-level counts of adults by sex, race/ethnicity, age, education and income for the 261 study-area tracts, from the ACS 2015–2019 tables |
| 2. Population synthesis | `synthetic population/population_synthesis.R` | Synthetic adults with demographics and vaccination intention (IPF fitted to the tract constraints). *Full synthetic populations are restricted. |
| 3. Mobility assignment | `Mobility Assignment/assigning_mobility.R` | Expanded ABM input populations, with: NHTS trip chains, homes, schools and workplaces (LODES) |
| 4. Dwell times | `Mobility Assignment/dwell_times.R` | `trip_sequences.json` (time spent at each stop) |
| 5. Uniform vaccination | `synthetic population/imposing_behavior.R` | Uniform (IMPOSED) ABM input population |
| 6. Run the ABM | `ABM/main_abm_model.py`, `ABM/run_batch.slurm` | One agent log per run (3 scenarios × 40 runs) |
| 7. Post-processing | `ABM Outputs/process_abm_outputs.py` | Files in the three scenario folders of `ABM Outputs/` (first 30 runs) |
| 8. Results | Scripts in `Figures/`, `Tables/`, `Supplementary Information/` | Figures 1–9, Table 1, Tables S1–S11 |

Run the ABM from the main repository folder, for example:

```bash
mpirun -n 64 python ABM/main_abm_model.py ABM/config/config_synthesized.yaml   # one run
sbatch --export=ALL,SCENARIO=synthesized ABM/run_batch.slurm                    # 40 runs on a SLURM cluster
```

The population synthesis is adapted from the IPF-based approach of Von Hoene et al. (2025). The ABM is adapted from Atwal et al. (2026); the only changes are that agents are read from this study's synthetic populations and that each agent has a vaccination status (vaccinated agents cannot be infected). See `ABM/README.md` for details.

> Von Hoene, E. et al. (2025). Synthetic population generation with public health characteristics for spatial agent-based models. *PLOS Computational Biology*, 21(3), e1012439. https://doi.org/10.1371/journal.pcbi.1012439
>
> Atwal, K.S. et al. (2026). Mobility and contact networks shape epidemic outcomes: A large-scale agent-based modeling study. *arXiv*. https://doi.org/10.48550/arXiv.2607.26217

---

## 5. Data availability

| Dataset | Used for | In this repository |
|---|---|---|
| American Community Survey (ACS) 2015–2019 5-year estimates (tables B01001, B01001H, B01001B, B01001I, B15001, B19001) | Tract-level demographic constraints; Figure 9 | Tables as downloaded from data.census.gov, and the processed study-area constraints |
| Understanding America Study (UAS) survey 282 (2021) | Individual demographics and vaccination intention | **Restricted** ([uasdata.usc.edu](https://uasdata.usc.edu/)); mock data included |
| National Household Travel Survey (NHTS) 2017 | Trip chains, start times and dwell times | Person file and processed trip chains, start and dwell times |
| LEHD-LODES 2019 origin-destination data | Home-to-work commuting | Virginia file |
| Fairfax County building footprints (2024) | Homes, workplaces, schools and other destinations | Included |
| Advan Weekly Patterns (2019) | Destination probabilities (errands, restaurants, recreation, hospitals, schools) | **Restricted** (commercial licence); mock data included |
| Observed COVID-19 case rates by tract, July 2021 | Comparison with simulated infection (Figures 7–9) | Included (Fairfax County Government, from VEDSS records) |
| Virginia Department of Health vaccination data by tract, December 2021 | Vaccination benchmark (Table S5) | Included |
| CDC/ATSDR Social Vulnerability Index 2022 | Figure 6 | Included |
| 2010 census tract boundaries | Maps and spatial statistics | Included |

**Restricted data and mock replacements.** UAS microdata and Advan data cannot be shared, and the agent logs of the model runs were not kept (each was larger than 70 GB). For each of these, a mock file with the same structure but random values is included, together with the script that made it, so that every step of the code can be run:

| Restricted | Mock replacement |
|---|---|
| UAS survey 282 | `synthetic population/Input Data/uas282_mocked_survey_data.xlsx` |
| Synthetic population with demographics (derived from UAS) | `synthetic population/uas282_mocked_synthetic_population_demographics.zip` |
| Advan destination probabilities | `ABM/input/*_dict_mocked.json`, `Mobility Assignment/Mobility Data/schools_dict_mocked.json` |
| Agent logs of the model runs | `ABM Outputs/Mock Runs.zip` |

Results produced from mock data show how the code works but do **not** reproduce the reported values. Some scripts also contain the path where the real restricted files would go (a `Restricted Data/` folder, not included); these paths are only for researchers with access to the restricted data and are not used when running with the mock data. The ABM input populations used in the study (agent tract, trip chain and vaccination status, without demographics) are shared in `ABM/input/`.

---

## 6. Reproducibility notes

- **Reproduced exactly:** the census tract constraints (`spatial_aggregate_ipf_data_processing.R`, from the downloaded ACS tables); all figures, Table 1, the supplementary tables that use shared data, and every value reported in the paper (from the included model outputs and ABM input populations). Run on the study's synthesized population in `ABM/input/`, `dwell_times.R` and `imposing_behavior.R` reproduce the study's dwell time file and uniform population byte for byte.
- **Restricted tables:** Tables S1, S3, S4, S7 and the demographic rows of Table S5 need UAS-derived data; with `--mock` they are produced from mock data.
- **Random steps:** population synthesis (integerisation) and mobility assignment (homes, schools, workplaces) involve random draws that were not all seeded in the study, so re-running them gives an equally valid but different population. The ABM input populations in `ABM/input/` were used for all results.
- **ABM:** the 95 initially infectious agents are fixed by a seed; other random processes are not seeded so that runs are independent. The study runs used the real Advan destination probabilities; with the mock probabilities included here, the model runs but its results differ from the paper.

Full details: [Reproducibility Notes.docx](Reproducibility%20Notes.docx).

---

## 7. Requirements

**Python 3** (tested with 3.13): `numpy`, `pandas`, `matplotlib`, `geopandas`, `scipy`, `statsmodels`, `esda`, `libpysal`, `polars`, `pyarrow`, `openpyxl`. The ABM also needs `mpi4py`, `repast4py` and an MPI installation.

```bash
pip install -r requirements.txt
```

`repast4py` must be built against your MPI installation; if `pip install repast4py` fails, use `env CC=mpicxx CXX=mpicxx pip install repast4py` (see the [Repast4Py documentation](https://repast.github.io/repast4py.site/)).

**R 4** (tested with 4.3): `dplyr`, `tidyr`, `stringr`, `readxl`, `writexl`, `jsonlite`.

```r
install.packages(c("dplyr", "tidyr", "stringr", "readxl", "writexl", "jsonlite"))
```

---

## 8. Citation

Citation information for the accompanying manuscript will be added after peer review. Please also cite the population synthesis method (Von Hoene et al., 2025) and the spatial ABM (Atwal et al., 2026) listed in [Section 4](#4-workflow).
