load_sales <- function(path) {
  read.csv(path)
}

total_by_region <- function(sales) {
  aggregate(amount ~ region, data = sales, FUN = sum)
}
