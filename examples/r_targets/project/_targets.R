library(targets)
tar_source()

list(
  tar_target(raw_file, "data/temperatures.csv", format = "file"),
  tar_target(raw, read_temperatures(raw_file)),
  tar_target(summary, summarise_temperatures(raw))
)
