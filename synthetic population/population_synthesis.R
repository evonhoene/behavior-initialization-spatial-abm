# population_synthesis.R
#
# Builds the synthetic population of adults (18+) for the study area (Fairfax County and
# the City of Fairfax, Virginia; 261 census tracts) with iterative proportional fitting
# (IPF). Each Understanding America Study (UAS) survey 282 respondent is given a weight in
# each census tract so that the weighted respondents match the tract's American Community
# Survey (ACS) 2015-2019 counts by sex, race/ethnicity, age, education and household
# income. The weights are then converted to whole numbers (integerisation) and each
# respondent is copied that many times into each tract (expansion), keeping their
# demographics and vaccination intention (replication).
#
# Steps
#   1. Read the survey and ACS tract data
#   2. IPF: adjust weights one constraint at a time (age, sex, race, education, income)
#   3. Integerisation: truncate, replicate, sample (TRS)
#   4. Expansion: one row per synthetic person (respondent ID and tract)
#   5. Replication: attach each respondent's demographics and vaccination intention
#
# Run from the main repository folder:
#   Rscript "synthetic population/population_synthesis.R"
#
# Inputs (synthetic population/Input Data/)
#   uas282_mocked_survey_data.xlsx      MOCK survey data (random values; see
#                                       make_mock_uas_survey.R). The real UAS survey 282
#                                       file (uas282_edited4IPF_for_syn_pops.xlsx) cannot be
#                                       shared under the UAS data use agreement; to use it,
#                                       change survey_file below.
#   FAIRFAX_census_tract_ACS_19FY_cleaned.xlsx
#                                       ACS 2015-2019 adult counts by sex, race/ethnicity,
#                                       age, education and household income for the 261
#                                       census tracts in the study area
#
# Outputs (synthetic population/Output Data/)
#   marginals.xlsx                      IPF weights (respondents x tracts)
#   results.xlsx                        integer weights (respondents x tracts)
#   uas282_expanded_dataset.csv         one row per synthetic person: IndividualID, CensusTractID
#   uas282_replicated_individuals.csv   the same rows with demographics and vaccination intention
#
# The replicated individuals are then given NHTS trip chains, homes, workplaces and schools
# (next step), giving
#   uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_demographics_vaccine_BEFORE_FILTERING.csv
#
# Notes on reproducing the published population
#   - The integerisation step samples at random. No random seed was set when the published
#     population was built, so re-running this script with the real survey data gives a
#     population that differs slightly from the published one (tract totals differ by a few
#     people). The study's ABM input populations are shared in ABM/input/.
#   - With the mock survey data, the population has the right size and tract totals but its
#     demographics and vaccination are random.

suppressPackageStartupMessages({
  library(readxl)
  library(writexl)
  library(dplyr)
  library(tidyr)
})

# ---- File paths (relative to the main repository folder) ----------------------------
survey_file <- "synthetic population/Input Data/uas282_mocked_survey_data.xlsx"
# Real survey data (restricted; NOT included in the repository). Researchers with access to
# the UAS data can place the file in a "Restricted Data/" folder and use this line instead:
# survey_file <- "Restricted Data/uas282_edited4IPF_for_syn_pops.xlsx"
census_file <- "synthetic population/Input Data/FAIRFAX_census_tract_ACS_19FY_cleaned.xlsx"

out_dir         <- "synthetic population/Output Data"
weights_file    <- file.path(out_dir, "marginals.xlsx")
integer_file    <- file.path(out_dir, "results.xlsx")
expanded_file   <- file.path(out_dir, "uas282_expanded_dataset.csv")
replicated_file <- file.path(out_dir, "uas282_replicated_individuals.csv")
dir.create(out_dir, showWarnings = FALSE, recursive = TRUE)

# ---- Parameters ----------------------------------------------------------------------
study_area_county_fips <- c(51059, 51600)  # Fairfax County and the City of Fairfax
n_iterations <- 2    # number of full IPF passes over all five constraints (2 reproduces the
                     # published population most closely)
set.seed(123)        # seed for integerisation (not set for the published population)

# The five constraints and their categories. Survey and ACS columns use the same names.
#   sex        male, female
#   race       race1 White, race2 Black, race3 Hispanic, race4 Other
#   age        age1 18-29, age2 30-49, age3 50-64, age4 65+
#   education  n_bach less than a bachelor's degree, bach bachelor's degree or higher
#   income     income1 < $25,000, income2 $25,000-49,999, income3 $50,000-99,999,
#              income4 $100,000 or more
constraint_vars <- c("male", "female",
                     "race1", "race2", "race3", "race4",
                     "age1", "age2", "age3", "age4",
                     "n_bach", "bach",
                     "income1", "income2", "income3", "income4")

# Order in which IPF adjusts the constraints
constraint_order <- list(
  age       = c("age1", "age2", "age3", "age4"),
  sex       = c("male", "female"),
  race      = c("race1", "race2", "race3", "race4"),
  education = c("n_bach", "bach"),
  income    = c("income1", "income2", "income3", "income4")
)


########################## 1. READING IN DATA ##########################################

## --- Individual-level survey data --- ##
# Keep the respondent ID and the 0/1 indicator columns for each category. Each respondent
# has exactly one 1 in each constraint (e.g. male = 1 and female = 0).
survey <- read_excel(survey_file)
selected_data <- select(survey, ID, all_of(constraint_vars))

# Individual-level matrix (respondents x categories) used in IPF
ind <- as.matrix(selected_data[, constraint_vars])
rownames(ind) <- selected_data$ID

## --- Spatial data: ACS adult counts by census tract --- ##
census <- read_excel(census_file) %>%
  filter(county_fips %in% study_area_county_fips)
census_select <- select(census, GEO_ID, all_of(constraint_vars))

# Tract-level matrix (tracts x categories)
cons <- as.matrix(census_select[, constraint_vars])
rownames(cons) <- census_select$GEO_ID

# Negative counts for the "Other" race category are set to 0 (they arise from overlap
# between the ACS race tables)
cons[, "race4"][cons[, "race4"] < 0] <- 0
# IPF cannot scale weights to exactly 0, so 0 counts are set to a very small number
cons[cons == 0] <- 0.000001

## --- Checking totals for constraints --- ##
# Each respondent should be counted once per constraint, so the individual-level matrix
# should sum to (number of respondents x 5 constraints)
stopifnot(sum(ind) == nrow(ind) * length(constraint_order))
message(sprintf("Survey respondents: %d   Census tracts: %d   Adults in tracts (ACS): %s",
                nrow(ind), nrow(cons), format(sum(census$total_pop_18o), big.mark = ",")))

# In each tract, every constraint should add up to (about) the same total of adults
for (name in names(constraint_order)) {
  totals <- rowSums(cons[, constraint_order[[name]]])
  message(sprintf("  %-9s tract totals, first 5: %s", name,
                  paste(round(totals[1:5]), collapse = ", ")))
}


########################## 2. ITERATIVE PROPORTIONAL FITTING ###########################

# Weighted count of each category in each tract (tracts x categories):
# sum over respondents of (respondent's 0/1 indicator x respondent's weight in that tract)
aggregate_counts <- function(weights) {
  t(weights) %*% ind
}

# Fit of the weighted counts to the ACS counts (correlation over all tracts and categories)
fit <- function(weights) {
  cor(as.vector(cons), as.vector(aggregate_counts(weights)))
}

# Starting weights: every respondent has a weight of 1 in every tract
# (respondents x tracts)
weights <- matrix(1, nrow = nrow(ind), ncol = nrow(cons),
                  dimnames = list(rownames(ind), rownames(cons)))
message(sprintf("\nIPF  start            r = %.4f", fit(weights)))

for (iteration in seq_len(n_iterations)) {
  for (name in names(constraint_order)) {
    categories <- constraint_order[[name]]

    # Current weighted counts in each tract
    cen.agg <- aggregate_counts(weights)

    # For each tract and category: ratio of the ACS count to the current weighted count
    # (tracts x categories)
    ratio <- cons[, categories] / cen.agg[, categories]

    # Each respondent's weight in each tract is multiplied by the ratio for the category
    # they belong to (e.g. all aged 18-29 respondents in tract j get the ratio for age1 in
    # tract j). Because each respondent is in exactly one category, ind %*% t(ratio) gives
    # each respondent's ratio in every tract (respondents x tracts).
    weights <- weights * (ind[, categories] %*% t(ratio))

    message(sprintf("IPF  pass %d  %-9s r = %.4f", iteration, name, fit(weights)))
  }
}

# Fit by tract: correlation between ACS counts and weighted counts in each tract
tract_fit <- sapply(seq_len(nrow(cons)), function(j) cor(cons[j, ], aggregate_counts(weights)[j, ]))
message(sprintf("Tract-level fit: median r = %.4f (min %.4f)", median(tract_fit), min(tract_fit)))

# Save the IPF weights (first column = respondent ID, one column per tract)
write_xlsx(data.frame(ID = rownames(weights), weights, check.names = FALSE), weights_file)


########################## 3. INTEGERISATION ############################################

## Truncate, replicate, sample (TRS)
int_trs <- function(x) {
  # converting to a vector
  xv <- as.vector(x)
  # integer part of each weight: round each weight down to the nearest whole number
  xint <- floor(xv)
  # decimal part of each weight
  r <- xv - xint
  # the sum of all decimal parts, rounded, is the number of people still to add
  def <- round(sum(r))
  # people to add are sampled with probability proportional to their decimal parts
  topup <- sample(length(x), size = def, prob = r)
  # the integer weights of the sampled people are increased by 1
  xint[topup] <- xint[topup] + 1
  # reshape into a matrix with the same rows (respondents) and columns (tracts)
  dim(xint) <- dim(x)
  dimnames(xint) <- dimnames(x)
  xint
}

int_weights <- int_trs(weights)
message(sprintf("\nSynthetic population size: %s", format(sum(int_weights), big.mark = ",")))

# Save the integer weights (first column = respondent ID, one column per tract)
ints <- data.frame(ID = as.numeric(rownames(int_weights)), int_weights, check.names = FALSE)
write_xlsx(ints, integer_file)


########################## 4. EXPANSION #################################################

# Convert to long data: each row is a combination of a respondent and a census tract,
# with the number of copies of that respondent in that tract
long_data <- ints %>%
  pivot_longer(cols = -1, names_to = "CensusTractID", values_to = "Count") %>%
  rename(IndividualID = 1)

# Expand: repeat each row Count times, giving one row per synthetic person
expanded_data <- long_data %>%
  uncount(Count)

# Written as CSV (too large for Excel)
write.csv(expanded_data, expanded_file, row.names = FALSE)


########################## 5. REPLICATING INDIVIDUALS ###################################

# Attach each respondent's demographics and vaccination intention
# (vaccine = 1 if somewhat or very likely to get vaccinated)
merged_data <- left_join(expanded_data,
                         select(survey, ID, vaccine, all_of(constraint_vars)),
                         by = c("IndividualID" = "ID"))

write.csv(merged_data, replicated_file, row.names = FALSE)
message(sprintf("Wrote %s synthetic people in %d tracts to %s",
                format(nrow(merged_data), big.mark = ","),
                length(unique(merged_data$CensusTractID)), replicated_file))
