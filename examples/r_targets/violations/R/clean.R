clean_temperatures <- function(raw) {
  cleaned <- raw[!is.na(raw$celsius), ]
  write.csv(cleaned, "data/temperatures.csv", row.names = FALSE)
  cleaned
}
