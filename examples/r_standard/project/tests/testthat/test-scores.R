test_that("score_mean leaves out missing scores", {
  expect_equal(score_mean(c(2, NA, 4)), 3)
})
