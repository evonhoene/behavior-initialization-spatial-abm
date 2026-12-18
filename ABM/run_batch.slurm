#!/bin/bash
# ---------------------------------------------------------------------------------------
# Runs the ABM repeatedly for one scenario as a SLURM job array (one array task = one run).
#
# Submit from the main repository folder, choosing the scenario (create ABM/output first:
# mkdir -p ABM/output, because SLURM writes its .out/.err files there):
#     sbatch --export=ALL,SCENARIO=baseline    ABM/run_batch.slurm
#     sbatch --export=ALL,SCENARIO=uniform     ABM/run_batch.slurm
#     sbatch --export=ALL,SCENARIO=synthesized ABM/run_batch.slurm
#
# 40 runs were submitted per scenario so that at least 30 completed runs were available;
# the post-processing (ABM Outputs/process_abm_outputs.py) uses the first 30 completed runs.
# Each run writes its agent log to ABM/output/<prefix>/, named like the study runs:
#     <prefix>.csv (array task 1), <prefix>_1.csv (task 2), <prefix>_2.csv (task 3), ...
#
# Resources are those used for the study (64 MPI processes, 400 GB memory, about 10 hours
# per run for 893,834 agents). Change the partition and environment lines for your cluster.
# ---------------------------------------------------------------------------------------
#SBATCH --job-name=abm_batch
#SBATCH --output=ABM/output/%x-%A_%a.out
#SBATCH --error=ABM/output/%x-%A_%a.err
#SBATCH --nodes=1
#SBATCH --ntasks=64
#SBATCH --cpus-per-task=1
#SBATCH --time=0-10:00:00
#SBATCH --mem=400GB
#SBATCH --partition=normal
#SBATCH --array=1-40

# Python environment with mpi4py and repast4py (change to your own environment)
source ~/envs/deer_env/bin/activate

# Scenario -> config file and log prefix
case "$SCENARIO" in
  baseline)    PREFIX=NO_behavior_batch ;;
  uniform)     PREFIX=IMPOSED_vaccine_batch ;;
  synthesized) PREFIX=SYNTHESIZED_vaccine_batch ;;
  *) echo "Set SCENARIO to baseline, uniform or synthesized"; exit 1 ;;
esac
CONFIG=ABM/config/config_${SCENARIO}.yaml
mkdir -p ABM/output/${PREFIX}

# Log file name for this run: no number for the first run, then _1, _2, ...
RUN=$((SLURM_ARRAY_TASK_ID - 1))
if [ "$RUN" -eq 0 ]; then LOG=ABM/output/${PREFIX}/${PREFIX}; else LOG=ABM/output/${PREFIX}/${PREFIX}_${RUN}; fi

echo "Scenario: $SCENARIO   run: $RUN   log: ${LOG}.csv"
mpirun -n 64 python ABM/main_abm_model.py "$CONFIG" "{\"agent_log_file\": \"${LOG}\"}"
