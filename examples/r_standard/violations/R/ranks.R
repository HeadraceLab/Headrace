# Wrong on purpose: a name that breaks the R naming conventions. The finding comes from R's built-in default
# styles, which apply with or without a rules file, so it is the same without one. What the template r_standard
# adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can change them, and
# in a project of several language families it writes the r family's rules into .headrace/rules.r.yaml.
#' Rank of each score
scoreRank <- function(scores) {
  rank(-scores)
}
