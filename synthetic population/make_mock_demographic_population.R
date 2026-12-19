# make_mock_demographic_population.R
#
# Creates a MOCK version of the agent-level synthetic population with demographics
# (uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv).
#
# Why: the real file holds each agent's demographics, which come from the UAS survey
# microdata and cannot be shared under the UAS data use agreement. The ABM input
# population (agent ID, census tract, trip chain, vaccination) is shared, so this mock
# keeps those shared columns and replaces only the restricted ones with random values.
# Tables built from the mock (Tables S3, S4, S7 and the demographic rows of Table S5)
# have the published structure but NOT the published numbers.
#
# Input (shared):
#   ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.zip
#     agent_id, census_tract and trip_chain are kept as they are.
#
# Output (one row per agent, 893,834 agents):
#   synthetic population/uas282_mocked_synthetic_population_demographics.csv
#   (zipped as uas282_mocked_synthetic_population_demographics.zip in the repository)
#   Columns:
#     agent_id, census_tract, trip_chain   copied from the ABM input
#     count_trips                          number of destinations in trip_chain
#     home_id                              last destination in trip_chain (agents end the
#                                          day at home)
#     work_id, school_id                   random building IDs drawn from the destinations
#                                          that appear in the trip chains (mock values)
#     male ... income4                     random demographics: each agent gets exactly one
#                                          category of sex, race, age, education and income
#
# Run from the main repository folder:
#   Rscript "synthetic population/make_mock_demographic_population.R"
# Takes about a minute.

set.seed(2026)

abm_input <- "ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.zip"   # read directly from the zip
out_file  <- "synthetic population/uas282_mocked_synthetic_population_demographics.csv"
dir.create(dirname(out_file), showWarnings = FALSE, recursive = TRUE)

# ---- Shared columns from the ABM input population ---------------------------------
# agent_id is read as a number and converted to an integer because a few IDs are stored
# in scientific notation in the CSV (e.g. 100000 as 1.00E+05)
agents <- read.csv(unz(abm_input, "uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv"), colClasses = c(agent_id = "numeric", census_tract = "character",
                                             trip_chain = "character"))[, c("agent_id", "census_tract", "trip_chain")]
agents$agent_id <- as.integer(agents$agent_id)
n_agents <- nrow(agents)

# Split each trip chain, e.g. "[160477, 94982, 'recreation', 94982]", into its destinations.
# Numbers are building IDs; quoted text is an activity type (e.g. 'recreation').
destinations <- strsplit(gsub("\\[|\\]|'| ", "", agents$trip_chain), ",")
agents$count_trips <- lengths(destinations)

# ---- Mock home, work and school IDs ---------------------------------------------------
# home_id: the last destination of the day
agents$home_id <- as.integer(vapply(destinations, function(d) d[length(d)], character(1)))

# work_id and school_id: random building IDs from all buildings visited in the trip chains
building_ids <- unique(suppressWarnings(as.integer(unlist(destinations))))
building_ids <- building_ids[!is.na(building_ids)]
agents$work_id   <- sample(building_ids, n_agents, replace = TRUE)
agents$school_id <- sample(building_ids, n_agents, replace = TRUE)

# ---- Mock demographics: one category per group, chosen at random ----------------------
one_hot_groups <- list(
  sex       = c("male", "female"),
  race      = c("race1", "race2", "race3", "race4"),
  age       = c("age1", "age2", "age3", "age4"),
  education = c("n_bach", "bach"),
  income    = c("income1", "income2", "income3", "income4")
)
for (group in one_hot_groups) {
  chosen <- sample(group, n_agents, replace = TRUE)
  for (category in group) {
    agents[[category]] <- as.integer(chosen == category)
  }
}

# ---- Checks ------------------------------------------------------------------------------
for (group in one_hot_groups) {
  stopifnot(all(rowSums(agents[, group]) == 1))  # exactly one category per group
}
stopifnot(!anyDuplicated(agents$agent_id), !anyNA(agents$home_id))

write.csv(agents, out_file, row.names = FALSE)
message(sprintf("Wrote %s mock agents in %d tracts to %s",
                format(n_agents, big.mark = ","), length(unique(agents$census_tract)), out_file))
