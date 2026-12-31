test_that("basket_total adds the prices", {
  expect_equal(basket_total(c(1, 2)), 3)
})
