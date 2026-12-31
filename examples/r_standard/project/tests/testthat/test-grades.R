test_that("a high score is an A", {
  expect_equal(as.character(score_grade(90)), "A")
})
