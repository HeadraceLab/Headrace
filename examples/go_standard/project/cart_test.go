package shop

import "testing"

func TestTotalAddsThePricesWithVat(t *testing.T) {
	var c Cart
	c.Add(40)
	c.Add(40)
	if got := c.Total(); got != 100 {
		t.Fatalf("Total() = %d, want 100", got)
	}
}
