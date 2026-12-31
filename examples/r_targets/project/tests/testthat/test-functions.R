test_that("the summary has one row per city", {
  raw <- data.frame(city = c("a", "a", "b"), celsius = c(1, 3, 5))
  expect_equal(nrow(summarise_temperatures(raw)), 2)
})
