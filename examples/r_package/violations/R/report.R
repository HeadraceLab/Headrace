#' A report on the prices the package ships
basket_report <- function() {
  source("data-raw/prices.R")
  basket_total(prices)
}
