# =============================================================================
# spatial_aggregate_ipf_data_processing.R
#
# Builds census tract-level counts of adults (18+) by sex, age, race/ethnicity,
# education, and household income from ACS 2015-2019 5-year detailed tables,
# for use as constraints (marginals) in population synthesis.
#
# Categories
#   sex        male, female
#   age        age1 18-29, age2 30-49, age3 50-64, age4 65+
#   race       race1 White non-Hispanic, race2 Black, race3 Hispanic,
#              race4 Other (remainder)
#   education  bach bachelor's degree or higher, n_bach less than bachelor's
#   income     income1 <$25k, income2 $25k-49,999, income3 $50k-99,999,
#              income4 $100k+ (household income shares applied to adults)
#
# Run from the main repository folder:
#   Rscript "synthetic population/spatial_aggregate_ipf_data_processing.R"
#
# Input (synthetic population/Spatial Demographic Data/)
#   ACS 2015-2019 5-year detailed tables for all US census tracts, downloaded from
#   data.census.gov on 20 February 2026, one zip file per table:
#     B01001   sex by age
#     B01001H  sex by age, White alone, not Hispanic or Latino
#     B01001B  sex by age, Black or African American alone
#     B01001I  sex by age, Hispanic or Latino
#     B15001   sex by age by educational attainment (18+)
#     B19001   household income
#   Each zip holds the table as ACSDT5Y2019.<table>-Data.csv, which is read directly
#   from the zip (no need to unzip).
#
# Output (synthetic population/Input Data/)
#   all_census_tract_ACS_19FY_cleaned.xlsx
#     One row per US census tract with adults (GEO_ID, the constraint counts above,
#     total_pop_18o, state_fips, county_fips and checks). population_synthesis.R
#     keeps the 261 study-area tracts (Fairfax County 51059 and the City of
#     Fairfax 51600, Virginia).
# =============================================================================

suppressPackageStartupMessages({
  library(dplyr)
  library(stringr)
  library(writexl)
})

# ---- File paths (relative to the main repository folder) --------------------
acs_dir <- "synthetic population/Spatial Demographic Data"
acs_tables <- list(
  sex_age   = "B01001",
  white     = "B01001H",
  black     = "B01001B",
  hispanic  = "B01001I",
  education = "B15001",
  income    = "B19001"
)
output_file <- "synthetic population/Input Data/all_census_tract_ACS_19FY_cleaned.xlsx"

dir.create(dirname(output_file), showWarnings = FALSE, recursive = TRUE)

# ---- Helper functions ----------------------------------------------------------
# Reads a data.census.gov table from its zip file: finds the zip for the table
# (e.g. ACSDT5Y2019.B01001_<download date>.zip), reads the -Data.csv inside it,
# drops the label row (second row of the file) and converts estimates to numbers.
read_acs_table <- function(table_id) {
  zip_file <- list.files(acs_dir, pattern = paste0("^ACSDT5Y2019\\.", table_id, "_.*\\.zip$"),
                         full.names = TRUE)
  stopifnot(length(zip_file) == 1)
  csv_name <- paste0("ACSDT5Y2019.", table_id, "-Data.csv")
  table <- read.csv(unz(zip_file, csv_name))
  # The files start with a byte-order mark, which R reads into the first column name
  # (e.g. "X...GEO_ID"); rename it to GEO_ID
  names(table)[1] <- "GEO_ID"
  table %>%
    slice(-1) %>%
    mutate(across(starts_with("B"), ~ suppressWarnings(as.numeric(gsub(",", "", .x)))))
}

# Sums ACS estimate columns given the table ID and line numbers
# (e.g. table "B01001", lines 3:6 -> B01001_003E + ... + B01001_006E).
sum_cols <- function(df, table_id, lines) {
  rowSums(df[, sprintf("%s_%03dE", table_id, lines)])
}

# Lines for adults aged 18+ in the race-specific tables (B01001H/B/I):
# male 18+ = lines 7-16, female 18+ = lines 22-31
adult_lines_race_tables <- c(7:16, 22:31)

# ---- Sex and age (B01001) -------------------------------------------------------
sex_age <- read_acs_table(acs_tables$sex_age) %>%
  mutate(
    male   = B01001_002E - sum_cols(., "B01001", 3:6),    # all males minus under 18
    female = B01001_026E - sum_cols(., "B01001", 27:30),  # all females minus under 18
    total_pop_18o = male + female,
    age1 = sum_cols(., "B01001", c(7:11, 31:35)),   # 18-29
    age2 = sum_cols(., "B01001", c(12:15, 36:39)),  # 30-49
    age3 = sum_cols(., "B01001", c(16:19, 40:43)),  # 50-64
    age4 = sum_cols(., "B01001", c(20:25, 44:49))   # 65+
  )

# ---- Race/ethnicity (B01001H, B01001B, B01001I) ---------------------------------
white <- read_acs_table(acs_tables$white) %>%
  mutate(race1 = sum_cols(., "B01001H", adult_lines_race_tables))
black <- read_acs_table(acs_tables$black) %>%
  mutate(race2 = sum_cols(., "B01001B", adult_lines_race_tables))
hispanic <- read_acs_table(acs_tables$hispanic) %>%
  mutate(race3 = sum_cols(., "B01001I", adult_lines_race_tables))

marginals <- white %>%
  select(GEO_ID, race1) %>%
  left_join(select(black, GEO_ID, race2), by = "GEO_ID") %>%
  left_join(select(hispanic, GEO_ID, race3), by = "GEO_ID") %>%
  left_join(
    select(sex_age, GEO_ID, age1, age2, age3, age4, male, female, total_pop_18o),
    by = "GEO_ID"
  ) %>%
  mutate(race4 = total_pop_18o - (race1 + race2 + race3)) %>%
  # Where "Other" is negative (overlap between race tables), subtract the
  # excess from Hispanic and set Other to 0
  mutate(
    race3 = race3 + ifelse(race4 < 0, race4, 0),
    race4 = ifelse(race4 < 0, 0, race4)
  )

# ---- Education (B15001) -------------------------------------------------------------
# Bachelor's degree (lines 9, 17, 25, 33, 41) or graduate/professional degree
# (lines 10, 18, 26, 34, 42) for the age groups 18-24, 25-34, 35-44, 45-64 and 65+.
# These line numbers are the ones used to build the population in the study.
education <- read_acs_table(acs_tables$education) %>%
  mutate(bach = sum_cols(., "B15001", c(9, 10, 17, 18, 25, 26, 33, 34, 41, 42)))

marginals <- marginals %>%
  left_join(select(education, GEO_ID, bach), by = "GEO_ID") %>%
  mutate(n_bach = total_pop_18o - bach)

# ---- Household income (B19001) -------------------------------------------------------
# Household income shares are applied to the adult population; income4 takes
# the remainder so the four categories sum to the adult total.
income <- read_acs_table(acs_tables$income) %>%
  mutate(
    perc_income1 = sum_cols(., "B19001", 2:5)   / B19001_001E,
    perc_income2 = sum_cols(., "B19001", 6:10)  / B19001_001E,
    perc_income3 = sum_cols(., "B19001", 11:13) / B19001_001E,
    perc_income4 = sum_cols(., "B19001", 14:17) / B19001_001E
  )

marginals <- marginals %>%
  left_join(
    select(income, GEO_ID, perc_income1, perc_income2, perc_income3, perc_income4),
    by = "GEO_ID"
  ) %>%
  mutate(
    income1 = round(total_pop_18o * perc_income1),
    income2 = round(total_pop_18o * perc_income2),
    income3 = round(total_pop_18o * perc_income3),
    income4 = total_pop_18o - (income1 + income2 + income3)
  )

# ---- Keep tracts with adults and check constraints ----------------------------------
marginals <- marginals %>%
  filter(total_pop_18o != 0) %>%
  mutate(
    state_fips  = as.numeric(str_sub(GEO_ID, 10, 11)),   # e.g. 51 (Virginia)
    county_fips = as.numeric(str_sub(GEO_ID, 10, 14)),   # e.g. 51059 (Fairfax County)
    age_check       = total_pop_18o - (age1 + age2 + age3 + age4),
    gender_check    = total_pop_18o - (male + female),
    race_check      = total_pop_18o - (race1 + race2 + race3 + race4),
    education_check = total_pop_18o - (bach + n_bach),
    income_check    = total_pop_18o - (income1 + income2 + income3 + income4)
  )

# Each constraint should add up to the adult total in every tract
checks <- c("age_check", "gender_check", "race_check", "education_check", "income_check")
if (any(as.matrix(marginals[, checks]) != 0, na.rm = TRUE)) {
  warning("Some tracts have category totals that differ from the adult total.")
}

write_xlsx(marginals, output_file)
message(sprintf("Wrote %s census tracts to %s", format(nrow(marginals), big.mark = ","), output_file))
