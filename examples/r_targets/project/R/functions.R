read_temperatures <- function(path) {
  read.csv(path)
}

summarise_temperatures <- function(raw) {
  aggregate(celsius ~ city, data = raw, FUN = mean)
}
