# make_mock_uas_survey.R
#
# Creates a MOCK version of the Understanding America Study (UAS) survey 282 file
# used for population synthesis (uas282_edited4IPF_for_syn_pops.xlsx).
#
# Why: the real UAS microdata cannot be shared under the UAS data use agreement.
# This mock file has the same columns the population synthesis code uses, so the
# code can be run end to end. The values are random, so a synthetic population built
# from it will NOT reproduce the published results.
#
# What it contains (4,466 respondents, IDs 1-4466):
#   - ID
#   - the IPF constraint variables. These are one-hot groups, so each respondent gets
#     exactly one 1 in each group (otherwise IPF cannot run):
#       sex       male, female
#       race      race1, race2, race3, race4
#       age       age1, age2, age3, age4
#       education n_bach, bach
#       income    income1, income2, income3, income4
#   - vaccine (vaccination intention), a random 0 or 1.
#
# Run from the main repository folder:
#   Rscript "synthetic population/make_mock_uas_survey.R"
#
# Output:
#   synthetic population/Input Data/uas282_mocked_survey_data.xlsx
# population_synthesis.R reads this file by default.

library(writexl)

set.seed(2026)
n_respondents <- 4466
out_file <- "synthetic population/Input Data/uas282_mocked_survey_data.xlsx"
dir.create(dirname(out_file), showWarnings = FALSE, recursive = TRUE)

mock <- data.frame(ID = seq_len(n_respondents))

# ---- One-hot constraint groups: pick one category at random per respondent ----
one_hot_groups <- list(
  sex       = c("male", "female"),
  race      = c("race1", "race2", "race3", "race4"),
  age       = c("age1", "age2", "age3", "age4"),
  education = c("n_bach", "bach"),
  income    = c("income1", "income2", "income3", "income4")
)

for (group in one_hot_groups) {
  chosen <- sample(group, n_respondents, replace = TRUE)
  for (category in group) {
    mock[[category]] <- as.integer(chosen == category)
  }
}

# ---- Vaccination intention: random 0/1 -----------------------------------------
mock$vaccine <- sample(c(0L, 1L), n_respondents, replace = TRUE)

# ---- Checks ---------------------------------------------------------------------
for (group in one_hot_groups) {
  stopifnot(all(rowSums(mock[, group]) == 1))  # exactly one category per group
}
stopifnot(nrow(mock) == n_respondents, !anyDuplicated(mock$ID))

write_xlsx(mock, out_file)
message(sprintf("Wrote %d mock respondents (%d columns) to %s",
                nrow(mock), ncol(mock), out_file))
