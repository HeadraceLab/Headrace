package shop

// VatPercent is the VAT added to every total.
const VatPercent = 25

func withVat(cents int) int {
	return cents * (100 + VatPercent) / 100
}
