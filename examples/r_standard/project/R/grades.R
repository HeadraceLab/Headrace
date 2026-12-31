#' Letter grade of a score
score_grade <- function(score) {
  cut(score, breaks = c(-Inf, 50, 75, Inf), labels = c("C", "B", "A"))
}
