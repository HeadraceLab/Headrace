package shop

import "testing"

func TestWithVatAddsAQuarter(t *testing.T) {
	if got := withVat(80); got != 100 {
		t.Fatalf("withVat(80) = %d, want 100", got)
	}
}
