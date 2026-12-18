# Spatial agent-based model (ABM)

Code for the spatial ABM of infectious disease spread used to simulate the three scenarios in
the paper: no vaccination (baseline), uniform vaccination assignment ("IMPOSED") and
synthesized vaccination assignment ("SYNTHESIZED").

The model is adapted from the ABM of Atwal et al. (2026), in which agents follow daily
activity schedules from the 2017 National Household Travel Survey (NHTS) and destinations are
chosen using LODES commuting flows and Advan foot-traffic data. The only changes made for this
study are that (1) agents are read from this study's synthetic populations and (2) each agent
has a vaccination status; vaccinated agents cannot be infected.

## Folder contents

| File | Description |
|---|---|
| `main_abm_model.py` | Main script: sets up the model, reads the inputs, moves agents through their daily schedules, handles contacts and transmission, and writes the agent log. |
| `human_agent/human_agent.py` | The human agent: its state variables (home, trip chain, census tract, vaccination status, disease state and timers) and movement on the grid. |
| `human_agent/disease.py` | Disease states (susceptible, exposed, infectious, recovered) and the transitions between them. |
| `config/config_baseline.yaml` | Parameters and file paths for the baseline scenario (no vaccination). |
| `config/config_uniform.yaml` | Parameters and file paths for the uniform scenario. |
| `config/config_synthesized.yaml` | Parameters and file paths for the synthesized scenario. |
| `run_batch.slurm` | SLURM script that runs one scenario 40 times as a job array. |
| `input/` | Input files (see below). |
| `output/` | Created by the runs: one agent log per run. |

The three config files are identical except for the population file (`input_agents`) and the
output name (`agent_log_file`). In the baseline population file, the `vaccinated` column is 0
for every agent.

## Model summary

| Setting | Value |
|---|---|
| Time step | 1 hour (1 tick); 1,200 ticks = 50 days |
| Agents | 893,834 adults in Fairfax County and the City of Fairfax, Virginia |
| Contacts | each agent meets up to round(log2(n)) of the n agents at its location per tick |
| Transmission | probability 0.10 per contact per tick; 0 if the contact is vaccinated |
| Disease states | susceptible → exposed (1–2 days) → infectious (1–5 days) → recovered (10–20 days) → susceptible |
| Initial infections | 95 agents, all in census tract 51059440800 |

## Inputs (`ABM/input/`)

| File | Content | Shared |
|---|---|---|
| `uas282_..._NO_vaccine_behavior.csv`, `..._IMPOSED_vaccine_behavior.csv`, `..._SYNTHESIZED_vaccine_behavior.csv` | Synthetic populations, one row per agent: `agent_id, nhts_id, agent_type, census_tract, trip_chain, vaccinated` | No: derived from the Understanding America Study (UAS) |
| `input_buildings_ffx.csv` | Building IDs, types and centroids (Fairfax County building footprints) | Yes |
| `trip_sequences.json` | Time spent at each activity, for each NHTS respondent | Yes |
| `restaurants_dict.json`, `recreation_dict.json`, `errands_dict.json`, `hospitals_dict.json` | For each census tract, candidate destination buildings and their visit probabilities | No: derived from Advan foot-traffic data (commercial licence). ***However, mocked data is included in the 'input' folder. |

## How to run

Requirements: Python 3, an MPI installation, and the Python packages `mpi4py`, `repast4py`,
`numpy`, `pandas` and `PyYAML`.

All commands are run from the main repository folder.

One run of one scenario (here on 64 processes):

```bash
mkdir -p ABM/output/SYNTHESIZED_vaccine_batch
mpirun -n 64 python ABM/main_abm_model.py ABM/config/config_synthesized.yaml
```

All runs of a scenario on a SLURM cluster, as done for the study (40 runs per scenario):

```bash
mkdir -p ABM/output
sbatch --export=ALL,SCENARIO=baseline    ABM/run_batch.slurm
sbatch --export=ALL,SCENARIO=uniform     ABM/run_batch.slurm
sbatch --export=ALL,SCENARIO=synthesized ABM/run_batch.slurm
```

Each run writes one agent log to `ABM/output/<prefix>/`, with one row per agent per tick and the
columns `tick, agent_id, disease_state, x, y, n_infected, agents_contacted`. The first run is
named `<prefix>.csv` and later runs `<prefix>_1.csv`, `<prefix>_2.csv`, and so on. The prefixes
are `NO_behavior_batch`, `IMPOSED_vaccine_batch` and `SYNTHESIZED_vaccine_batch`.

The agent logs are then summarized by `ABM Outputs/process_abm_outputs.py`, which uses the first
30 completed runs of each scenario (see the `ABM Outputs` folder).

## Notes on reproducing the results

- **Runs are not exactly repeatable.** The agents seeded as infectious are drawn with a fixed
  seed, so they are the same in every run. Destination choices, contacts' infection draws and
  disease-state durations use unseeded random numbers, so each run differs, as intended for
  30 independent runs. Re-running the model gives results that differ slightly from the study
  runs, within the small variation across runs reported in the paper (for example, a standard
  deviation of at most 0.06 percentage points in the percentage of agents ever infected).
- **The original agent logs were not kept** because each run's log was larger than 70 GB. Their
  post-processed results are in `ABM Outputs`, and mock agent logs are provided in
  `ABM Outputs/Mock Runs` to demonstrate the post-processing.
- **Restricted inputs.** The synthetic populations and the Advan-derived destination files cannot
  be shared (see the table above), so the study runs cannot be repeated with the shared files
  alone. However, mocked data is included in the 'input' folder. 
- **`n_infected`** in the agent log counts successful transmission draws made by an infectious
  agent, including draws for contacts that were already infected or immune. It is not used in
  any result.
