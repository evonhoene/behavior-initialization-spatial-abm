# imposing_behavior.R
#
# Creates the ABM input population for the UNIFORM (imposed) vaccination approach.
#
# In the synthesized approach, each agent's vaccination status comes from the vaccination
# intention of the survey respondent they were copied from (68.4% vaccinated overall,
# varying by demographics and census tract). In the uniform approach, vaccination is
# imposed instead: 70% of all agents are chosen at random and set as vaccinated, regardless
# of their demographics or census tract. Everything else in the file (agent IDs, census
# tracts, trip chains) is unchanged, so the two approaches differ only in who is vaccinated.
#
# Exactly round(0.70 x number of agents) agents are vaccinated (625,684 of 893,834), drawn
# without replacement from the whole study area. Tract-level rates therefore vary slightly
# around 70% by chance.
#
# Run from the main repository folder:
#   Rscript "synthetic population/imposing_behavior.R"
#
# Input
#   ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv
#     ABM input population for the synthesized approach (one row per agent:
#     agent_id, nhts_id, agent_type, census_tract, trip_chain, vaccinated)
#
# Output
#   synthetic population/Output Data/uas282_ACS2019_population_with_NHTS_trip_chains_IMPOSED_vaccine_behavior.csv
#     Same file with `vaccinated` replaced. Written to Output Data so the published input
#     in ABM/input/ is never overwritten; copy it to ABM/input/ to use it in the ABM.
#
# Note on reproducing the published file
#   No random seed was recorded when the published uniform population was made, so this
#   script picks a different (but equally random) 70% of agents. The published file is
#   shared in ABM/input/ and was used for all results in the paper.

set.seed(2026)
uniform_rate <- 0.70   # share of agents vaccinated in the uniform approach

input_file  <- "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv"
output_file <- "synthetic population/Output Data/uas282_ACS2019_population_with_NHTS_trip_chains_IMPOSED_vaccine_behavior.csv"
dir.create(dirname(output_file), showWarnings = FALSE, recursive = TRUE)

# Read every column as text so all other values are written back exactly as they were
agents <- read.csv(input_file, colClasses = "character", check.names = FALSE)
n_agents <- nrow(agents)

# ---- Impose vaccination ----------------------------------------------------------------
n_vaccinated <- round(uniform_rate * n_agents)
vaccinated_rows <- sample(n_agents, size = n_vaccinated)   # random agents, no repeats

agents$vaccinated <- "0"
agents$vaccinated[vaccinated_rows] <- "1"

# ---- Checks ----------------------------------------------------------------------------------
stopifnot(sum(agents$vaccinated == "1") == n_vaccinated)
tract_rates <- tapply(agents$vaccinated == "1", agents$census_tract, mean) * 100
message(sprintf("Vaccinated: %s of %s agents (%.2f%%)",
                format(n_vaccinated, big.mark = ","), format(n_agents, big.mark = ","),
                100 * n_vaccinated / n_agents))
message(sprintf("Tract-level %% vaccinated: %.2f-%.2f%% across %d tracts",
                min(tract_rates), max(tract_rates), length(tract_rates)))

# ---- Save ----------------------------------------------------------------------------------
# Same format as the input file: no quotes, except around trip chains that contain a comma
# (more than one stop)
needs_quotes <- grepl(",", agents$trip_chain)
agents$trip_chain[needs_quotes] <- paste0('"', agents$trip_chain[needs_quotes], '"')
writeLines(paste(names(agents), collapse = ","), output_file)
write.table(agents, output_file, append = TRUE, sep = ",", row.names = FALSE,
            col.names = FALSE, quote = FALSE)
message(sprintf("Wrote %s", output_file))
