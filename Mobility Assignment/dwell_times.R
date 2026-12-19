# dwell_times.R
#
# Creates the dwell time file used by the ABM (trip_sequences.json): for each NHTS person
# whose trip chain is used by an agent, how long the person stays at each location during
# the day.
#
# For each NHTS person the list is
#   [time leaving home in the morning, dwell time at stop 1, dwell time at stop 2, ...,
#    dwell time at the last stop]
# in minutes, each rounded UP to a whole hour (the ABM runs in hourly time steps). The
# first value is the start time of the first trip (minutes after midnight). The last value
# is the rest of the day: 1440 minus the other (rounded) dwell times. Missing dwell times
# (coded -9 in NHTS) are dropped.
#
# Run from the main repository folder:
#   Rscript "Mobility Assignment/dwell_times.R"
#
# Inputs
#   Mobility Assignment/Mobility Data/NHTS2017_tables.zip
#     NHTS2017_dwell_time.csv   dwell time (minutes) at each stop, one row per NHTS person
#     NHTS2017_start_time.csv   start time (hhmm) of each trip, one row per NHTS person
#   Mobility Assignment/Output Data/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv
#     ABM input population from assigning_mobility.R; only NHTS persons used by an agent
#     (nhts_id) are kept
#
# Output
#   Mobility Assignment/Output Data/trip_sequences.json
#     {"<NHTS person ID>": [start, dwell 1, ..., last dwell], ...}
#   Run on the study's population (set population_file to the unzipped
#   ABM/input/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv),
#   this script reproduces the study's ABM/input/trip_sequences.json byte for byte.

suppressPackageStartupMessages({
  library(dplyr)
  library(jsonlite)
})

nhts_tables     <- "Mobility Assignment/Mobility Data/NHTS2017_tables.zip"
population_file <- "Mobility Assignment/Output Data/uas282_ACS2019_population_with_NHTS_trip_chains_SYNTHESIZED_vaccine_behavior.csv"
output_file     <- "Mobility Assignment/Output Data/trip_sequences.json"
dir.create(dirname(output_file), showWarnings = FALSE, recursive = TRUE)

# ---- Read data ----------------------------------------------------------------------
dwell_time <- read.csv(unz(nhts_tables, "NHTS2017_dwell_time.csv"))
start_time <- read.csv(unz(nhts_tables, "NHTS2017_start_time.csv"))
population <- read.csv(population_file, colClasses = c(nhts_id = "character"))

# Keep only the start time of the first trip (when the person leaves home)
dwell_time <- dwell_time %>%
  left_join(select(start_time, uniquepersonID, start_time1), by = "uniquepersonID")

# Convert the start time from hhmm (e.g. 1030) to minutes after midnight (e.g. 630)
dwell_time <- dwell_time %>%
  mutate(start_time1 = (start_time1 %/% 100) * 60 + (start_time1 %% 100))

# ---- Round every time up to a whole hour (60, 120, ...) ------------------------------
# Missing values (-9) and empty stops (NA) are left as they are
round_to_60 <- function(x) {
  ifelse(x > 0, ceiling(x / 60) * 60, x)
}
dwell_time <- dwell_time %>%
  mutate(across(-uniquepersonID, round_to_60))

# ---- Final dwell time: the rest of the day after the last trip ------------------------
dwell_cols <- grep("^dwell_time", names(dwell_time), value = TRUE)
dwell_time <- dwell_time %>%
  mutate(dwell_time_final = 1440 - rowSums(
    across(all_of(dwell_cols), ~ ifelse(. == -9, NA, .)), na.rm = TRUE))

# ---- Keep only NHTS persons used by an agent --------------------------------------------
dwell_time <- dwell_time %>%
  filter(as.character(uniquepersonID) %in% population$nhts_id)

# ---- Build each person's list: start time, dwell times, final dwell time ---------------
# (missing values, -9 and NA, are dropped)
sequence_cols <- c("start_time1", dwell_cols, "dwell_time_final")
values <- as.matrix(dwell_time[, sequence_cols])
values[values == -9] <- NA
trip_dict <- lapply(seq_len(nrow(values)), function(i) unname(values[i, !is.na(values[i, ])]))
names(trip_dict) <- as.character(dwell_time$uniquepersonID)

# ---- Days longer than 24 hours ------------------------------------------------------------
# Rounding every stop up to a whole hour can make a day add up to more than 24 hours, so
# the final dwell time is 0 or negative. In the study, the 5 NHTS persons for whom this
# happened were corrected by hand: one or more dwell times were shortened so that the final
# dwell time is 60 minutes. The same corrections are applied here.
manual_corrections <- list(
  "300239242" = c(600, 60, 60, 60, 60, 60, 60, 600, 180, 240, 60),
  "302178891" = c(480, 60, 60, 60, 60, 60, 60, 60, 60, 300, 60, 60, 300, 60, 120, 60),
  "303095611" = c(540, 180, 60, 60, 180, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 180, 60),
  "303498291" = c(540, 60, 720, 60, 300, 240, 60),
  "406508921" = c(480, 300, 60, 240, 60, 60, 240, 60, 60, 120, 180, 60)
)
for (id in intersect(names(manual_corrections), names(trip_dict))) {
  trip_dict[[id]] <- manual_corrections[[id]]
}

# Any other person with a final dwell time of 0 or less (e.g. when the script is run on a
# mock population that uses other NHTS persons): the shortfall is taken from the longest
# dwell time so that the final dwell time is 60 minutes.
for (id in names(trip_dict)) {
  v <- trip_dict[[id]]
  n <- length(v)
  if (n > 2 && v[n] <= 0) {
    longest <- which.max(v[2:(n - 1)]) + 1      # longest dwell, not counting the start time
    v[longest] <- v[longest] - (60 - v[n])
    v[n] <- 60
    trip_dict[[id]] <- v
  }
}

writeLines(toJSON(trip_dict, auto_unbox = TRUE), output_file, sep = "\r\n")   # Windows line ending, as in the study file
message(sprintf("Wrote dwell times for %s NHTS persons to %s",
                format(length(trip_dict), big.mark = ","), output_file))
