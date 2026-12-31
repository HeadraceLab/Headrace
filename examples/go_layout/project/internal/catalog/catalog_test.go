package catalog

import "testing"

func TestDefaultHoldsOneBook(t *testing.T) {
	if got := len(Default().Books()); got != 1 {
		t.Fatalf("len(Books()) = %d, want 1", got)
	}
}
