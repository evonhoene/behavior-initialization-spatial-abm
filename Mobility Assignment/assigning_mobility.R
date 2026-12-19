# assigning_mobility.R
#
# Gives each synthetic person a daily trip chain and the buildings they visit, and writes
# the ABM input population.
#
# Steps
#   1. NHTS persons: recode the 2017 National Household Travel Survey (NHTS) respondents
#      into the same demographic categories as the synthetic population
#   2. Matching: each synthetic person is matched at random to an NHTS person with exactly
#      the same sex, race/ethnicity, age, education and income, and takes that person's
#      trip chain (the purposes of their trips during the day)
#   3. Trip purposes: NHTS purpose codes are converted to the ABM's location types
#   4. Homes: a random residential building in the person's census tract
#   5. Schools: a school building chosen with the probabilities in the schools dictionary
#   6. Work tracts: a work census tract chosen with the probabilities of home-to-work
#      commuting flows from LODES (2019)
#   7. Workplaces: a random workplace building in the work tract
#   8. Trip chains: purposes replaced by building IDs (home, school, work); agents with 21
#      or more trips are removed; ABM input files are written
#
# Run from the main repository folder:
#   Rscript "synthetic population/assigning_mobility.R"
#
# Inputs
#   synthetic population/Output Data/uas282_replicated_individuals.csv
#       synthetic population with demographics and vaccination intention (from
#       population_synthesis.R; mock data unless run with the restricted survey data)
#   synthetic population/Mobility Data/
#       nhts_survey.zip             nhts.csv: NHTS 2017 person file (demographics)
#       nhts_trip_chains.zip        revised_trips.csv: each NHTS person's trip purposes in
#                                   order (trip_purpose1, trip_purpose2, ...) and agent type
#       input_buildings_spatially_joined_blocks.zip
#                                   input_buildings_spatially_joined_blocks.xlsx: buildings
#                                   in the study area with ID, type and census block
#       schools_dict_mocked.json    for each census tract, the school buildings attended and
#                                   their probabilities. MOCK: the real probabilities come
#                                   from Advan visit data, which cannot be shared
#       va_od_main_JT00_2019.csv.gz LODES 2019 origin-destination file for Virginia (all
#                                   jobs): workers by home block and work block
#
# Outputs (synthetic population/Output Data/)
#   uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv
#       every agent with demographics, vaccination intention, NHTS person, home, school,
#       work tract, workplace and trip chain
#   uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv
#       ABM input, synthesized vaccination (agent_id, nhts_id, agent_type, census_tract,
#       trip_chain, vaccinated)
#   uas282_ACS2019_population_with_NHTS_trip_chains_NO_vaccine_behavior.csv
#       ABM input for the baseline scenario (no one vaccinated)
#   The uniform (imposed) population is made from the synthesized ABM input by
#   imposing_behavior.R; dwell times (trip_sequences.json) by dwell_times.R.
#
# Notes on reproducing the published population
#   - Homes, schools and workplaces are drawn at random. Seeds were not recorded for all of
#     these draws in the study, and the schools dictionary here is mocked, so re-running
#     this script gives a different (equally valid) population. The published ABM input
#     populations in ABM/input/ were used for all results.
#   - Homes and workplaces are drawn with sample(buildings, ...), as in the study. Three
#     work tracts (51059430201, 51059431002, 51059461902) have only one workplace
#     building; for these, R's sample() on a single number n draws from 1:n, so agents
#     working there are given a random building ID up to that number (in the published
#     population, 263 of 893,834 agents).

suppressPackageStartupMessages({
  library(dplyr)
  library(readxl)
  library(jsonlite)
})

set.seed(123)

# ---- File paths (relative to the main repository folder) ----------------------------
population_file <- "synthetic population/Output Data/uas282_replicated_individuals.csv"
mobility_dir    <- "synthetic population/Mobility Data"
out_dir         <- "synthetic population/Output Data"
prefix          <- file.path(out_dir, "uas282_ACS2019_population_with_NHTS_trip_chains_")
dir.create(out_dir, showWarnings = FALSE, recursive = TRUE)

# Demographic categories (0/1 columns), the same in both populations
match_vars <- c("age1", "age2", "age3", "age4",
                "male", "female",
                "bach", "n_bach",
                "income1", "income2", "income3", "income4",
                "race1", "race2", "race3", "race4")

# For each group (e.g. census tract), draws one value per agent from that group's pool.
# pools: named list (group -> values); probs: optional named list (group -> probabilities).
# Agents whose group has no pool get NA.
#   r_sample = TRUE  uses sample(pool, ...), as in the study's R code (homes, workplaces,
#                    NHTS matching, work tracts)
#   r_sample = FALSE draws an element of the pool, as numpy.random.choice did in the
#                    study's Python code (schools)
draw_by_group <- function(group, pools, probs = NULL, r_sample = TRUE) {
  out <- rep(NA, length(group))
  for (g in intersect(unique(group), names(pools))) {
    rows <- which(group == g)
    pool <- pools[[g]]
    prob <- if (!is.null(probs)) probs[[g]]
    out[rows] <- if (r_sample) {
      sample(pool, length(rows), replace = TRUE, prob = prob)
    } else {
      pool[sample.int(length(pool), length(rows), replace = TRUE, prob = prob)]
    }
  }
  out
}


########################## READ DATA ##################################################
pop <- read.csv(population_file)
pop$census_tract <- substr(pop$CensusTractID, nchar(pop$CensusTractID) - 10, nchar(pop$CensusTractID))

nhts_pop   <- read.csv(unz(file.path(mobility_dir, "nhts_survey.zip"), "nhts.csv"))
nhts_trips <- read.csv(unz(file.path(mobility_dir, "nhts_trip_chains.zip"), "revised_trips.csv"))

# Buildings (the .xlsx is unzipped to a temporary folder first)
unzip(file.path(mobility_dir, "input_buildings_spatially_joined_blocks.zip"), exdir = tempdir())
buildings <- read_excel(file.path(tempdir(), "input_buildings_spatially_joined_blocks.xlsx")) %>%
  mutate(tract_id = substr(GEOID10, 1, 11), bldg_id = as.integer(bldg_id))

schools <- fromJSON(file.path(mobility_dir, "schools_dict_mocked.json"))
lodes   <- read.csv(gzfile(file.path(mobility_dir, "va_od_main_JT00_2019.csv.gz")),
                    colClasses = c(w_geocode = "character", h_geocode = "character"))

message(sprintf("Synthetic population: %s people", format(nrow(pop), big.mark = ",")))


########################## 1. NHTS PERSONS ############################################
# Unique person ID = household ID + person number (e.g. 30000007 + 1 = 300000071)
nhts_pop <- nhts_pop %>%
  mutate(uniquepersonID = paste0(HOUSEID, PERSONID))

# Remove persons with missing answers (negative codes) for age, race, sex, Hispanic
# origin, education or household income
nhts_pop <- nhts_pop %>%
  filter(R_AGE >= 0, R_RACE >= 0, R_SEX >= 0, R_HISP >= 0, EDUC >= 0, HHFAMINC >= 0)

# 0/1 demographic variables matching the synthetic population's categories
nhts_pop <- nhts_pop %>%
  mutate(
    age1 = ifelse(R_AGE >= 18 & R_AGE <= 29, 1, 0),
    age2 = ifelse(R_AGE >= 30 & R_AGE <= 49, 1, 0),
    age3 = ifelse(R_AGE >= 50 & R_AGE <= 64, 1, 0),
    age4 = ifelse(R_AGE >= 65, 1, 0),

    i_race1 = ifelse(R_RACE == 1, 1, 0),   # White
    i_race2 = ifelse(R_RACE == 2, 1, 0),   # Black
    i_race3 = ifelse(R_HISP == 1, 1, 0),   # Hispanic
    i_race4 = ifelse(i_race1 == 0 & i_race2 == 0 & i_race3 == 0, 1, 0),  # Other
    total_race = i_race1 + i_race2 + i_race3 + i_race4,

    bach   = ifelse(EDUC >= 4, 1, 0),      # 4 = bachelor's degree, 5 = graduate degree
    n_bach = ifelse(EDUC < 4, 1, 0),

    male   = ifelse(R_SEX == 1, 1, 0),
    female = ifelse(R_SEX == 2, 1, 0),

    income1 = ifelse(HHFAMINC %in% 1:3, 1, 0),  # < $25,000
    income2 = ifelse(HHFAMINC %in% 4:5, 1, 0),  # $25,000-49,999
    income3 = ifelse(HHFAMINC %in% 6:7, 1, 0),  # $50,000-99,999
    income4 = ifelse(HHFAMINC >= 8, 1, 0)       # $100,000 or more
  )

# Race/ethnicity as used in the study: persons who are both Hispanic and White, or both
# Hispanic and Black (total_race = 2), are put in the Other category; all others keep the
# category above.
nhts_pop <- nhts_pop %>%
  mutate(
    race1 = ifelse(total_race == 2, 0, i_race1),
    race2 = ifelse(total_race == 2, 0, i_race2),
    race3 = ifelse(total_race == 2, 0, i_race3),
    race4 = ifelse(total_race == 2, 1, i_race4)
  )

# Keep adults (18+) who have a trip chain
nhts_pop <- nhts_pop %>%
  filter(age1 + age2 + age3 + age4 == 1,
         uniquepersonID %in% as.character(nhts_trips$uniquepersonID))
message(sprintf("NHTS adults with trip chains: %s", format(nrow(nhts_pop), big.mark = ",")))


########################## 2. MATCHING ################################################
# A stratum is one combination of the 16 demographic variables, e.g. "0_1_0_0_1_0_..."
stratum_key <- function(df) do.call(paste, c(df[match_vars], sep = "_"))
pop$stratum_key      <- stratum_key(pop)
nhts_pop$stratum_key <- stratum_key(nhts_pop)

# For each stratum, the NHTS persons ("donors") in it
donors <- split(nhts_pop$uniquepersonID, nhts_pop$stratum_key)

missing_strata <- setdiff(unique(pop$stratum_key), names(donors))
if (length(missing_strata) > 0) {
  message(sprintf("%d strata (%s people) have no NHTS person and are removed",
                  length(missing_strata),
                  format(sum(pop$stratum_key %in% missing_strata), big.mark = ",")))
}

# Each synthetic person gets one random donor from their stratum
pop$nhts_id <- draw_by_group(pop$stratum_key, donors)
pop <- pop %>% filter(!is.na(nhts_id))

# Attach the donor's trip purposes and agent type
nhts_trips$uniquepersonID <- as.character(nhts_trips$uniquepersonID)
pop <- pop %>% left_join(nhts_trips, by = c("nhts_id" = "uniquepersonID"))
trip_cols <- grep("^trip_purpose", names(pop), value = TRUE)


########################## 3. TRIP PURPOSES ###########################################
# NHTS trip purpose codes used here:
#   1 home, 10 work, 20 school, 30 medical (hospitals), 40 shopping/errands,
#   50 social/recreational, 80 meals (restaurants), 97 other (errands)
# Home, work and school are replaced by building IDs in step 8.
purpose_names <- c("30" = "hospitals", "40" = "errands", "50" = "recreation",
                   "80" = "restaurants", "97" = "errands")
for (col in trip_cols) {
  values <- as.character(pop[[col]])
  recode <- values %in% names(purpose_names)
  values[recode] <- purpose_names[values[recode]]
  pop[[col]] <- values
}


########################## 4. HOMES ###################################################
# Residential buildings in each census tract
res_bldgs <- buildings %>% filter(bldg_type == "residential")
home_pools <- split(res_bldgs$bldg_id, res_bldgs$tract_id)

# Two tracts have no residential buildings; their agents live in a neighbouring tract's
# buildings (their census tract is unchanged)
home_tract <- pop$census_tract
home_tract[home_tract == "51059452802"] <- "51059452801"
home_tract[home_tract == "51059980100"] <- "51059431600"

pop$home_id <- draw_by_group(home_tract, home_pools)
stopifnot(!anyNA(pop$home_id))


########################## 5. SCHOOLS #################################################
# schools[[tract]] = list(building IDs, probabilities); agents in tracts not in the
# dictionary get no school (their school trips are dropped in step 8)
school_pools <- lapply(schools, function(s) as.integer(s[[1]]))
school_probs <- lapply(schools, function(s) as.numeric(s[[2]]))
pop$school_id <- draw_by_group(pop$census_tract, school_pools, school_probs, r_sample = FALSE)


########################## 6. WORK TRACTS (LODES) #####################################
# Workers by home tract and work tract, for homes and workplaces in the study area
# (Fairfax County 51059 and the City of Fairfax 51600)
study_counties <- c("51059", "51600")
od <- lodes %>%
  filter(substr(h_geocode, 1, 5) %in% study_counties,
         substr(w_geocode, 1, 5) %in% study_counties) %>%
  mutate(h_tract = substr(h_geocode, 1, 11), w_tract = substr(w_geocode, 1, 11)) %>%
  group_by(h_tract, w_tract) %>%
  summarise(workers = sum(S000), .groups = "drop") %>%
  group_by(h_tract) %>%
  mutate(prob = workers / sum(workers)) %>%       # share of the home tract's workers
  ungroup()

work_tract_pools <- split(od$w_tract, od$h_tract)
work_tract_probs <- split(od$prob, od$h_tract)
pop$work_tract_id <- draw_by_group(pop$census_tract, work_tract_pools, work_tract_probs)


########################## 7. WORKPLACES ##############################################
work_bldgs <- buildings %>% filter(bldg_type == "workplace")
work_pools <- split(work_bldgs$bldg_id, work_bldgs$tract_id)

# Three tracts have no workplace buildings; agents working there are given a workplace in
# a neighbouring tract
building_tract <- pop$work_tract_id
building_tract[building_tract == "51059420501"] <- "51059420502"
building_tract[building_tract == "51059431900"] <- "51059430802"
building_tract[building_tract == "51059421702"] <- "51059421701"

pop$work_id <- draw_by_group(building_tract, work_pools)


########################## 8. TRIP CHAINS #############################################
# Replace home (1), work (10) and school (20) with the agent's building IDs
for (col in trip_cols) {
  values <- pop[[col]]
  values[values %in% "1"]  <- pop$home_id[values %in% "1"]
  values[values %in% "10"] <- pop$work_id[values %in% "10"]
  values[values %in% "20"] <- pop$school_id[values %in% "20"]
  pop[[col]] <- values
}

# Combine the trip columns into one list per agent, e.g. "[68933, 'errands', 103714]":
# building IDs as numbers, location types in quotes; empty and missing values are dropped
trips <- as.matrix(pop[, trip_cols])
is_word <- !is.na(trips) & grepl("^[A-Za-z_]+$", trips)
trips[is_word] <- paste0("'", trips[is_word], "'")
pop$trip_chain <- apply(trips, 1, function(x) {
  paste0("[", paste(x[!is.na(x) & x != ""], collapse = ", "), "]")
})
pop$count_trips <- lengths(regmatches(pop$trip_chain, gregexpr(",", pop$trip_chain))) + 1

# Remove agents with 21 or more trips in a day
pop <- pop %>% filter(count_trips < 21)

# ABM identifiers
pop <- pop %>%
  mutate(agent_id   = seq_len(n()) - 1L,      # integer, so IDs such as 100000 are not written as 1e+05
         vaccinated = vaccine)


########################## SAVE #######################################################
# Writes a CSV in the format of the published ABM input files: no quotes, except around
# trip chains that contain a comma, and Windows line endings
write_abm_csv <- function(df, file) {
  chain <- df$trip_chain
  df$trip_chain <- ifelse(grepl(",", chain), paste0('"', chain, '"'), chain)
  writeLines(paste(names(df), collapse = ","), file, sep = "\r\n")
  write.table(df, file, append = TRUE, sep = ",", row.names = FALSE, col.names = FALSE,
              quote = FALSE, eol = "\r\n")
}

# Full population with demographics (restricted when made from the real survey data)
full <- pop %>%
  select(agent_id, IndividualID, nhts_id, agent_type, census_tract, home_id, school_id,
         work_tract_id, work_id, trip_chain, count_trips, vaccine, all_of(match_vars))
write.csv(full, paste0(prefix, "SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv"),
          row.names = FALSE)

# ABM inputs
abm <- pop %>% select(agent_id, nhts_id, agent_type, census_tract, trip_chain, vaccinated)
write_abm_csv(abm, paste0(prefix, "SYNTHESIZED_vaccine_behavior.csv"))
write_abm_csv(mutate(abm, vaccinated = 0), paste0(prefix, "NO_vaccine_behavior.csv"))

message(sprintf("Wrote %s agents in %d tracts (%.1f%% vaccinated) to %s",
                format(nrow(abm), big.mark = ","), length(unique(abm$census_tract)),
                100 * mean(abm$vaccinated), out_dir))
