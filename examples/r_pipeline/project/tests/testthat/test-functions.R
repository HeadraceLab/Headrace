test_that("totals are summed per region", {
  sales <- data.frame(region = c("n", "n", "s"), amount = c(1, 2, 5))
  expect_equal(total_by_region(sales)$amount, c(3, 5))
})
