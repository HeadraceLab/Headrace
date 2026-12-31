totals <- total_by_region(sales)
dir.create("output", showWarnings = FALSE)
write.csv(totals, "output/totals.csv", row.names = FALSE)
