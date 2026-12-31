#' Total price of a basket
#' @param prices a numeric vector of prices
basket_total <- function(prices) {
  sum(prices)
}

#' Number of items in a basket
#' @param prices a numeric vector of prices
basket_count <- function(prices) {
  length(prices)
}
