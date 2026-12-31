#' Mean of a set of scores
score_mean <- function(scores) {
  mean(scores, na.rm = TRUE)
}

#' Spread of a set of scores
score_spread <- function(scores) {
  max(scores) - min(scores)
}
