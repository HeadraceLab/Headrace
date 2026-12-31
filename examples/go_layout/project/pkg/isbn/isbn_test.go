package isbn

import "testing"

func TestFormatAddsThePrefix(t *testing.T) {
	if got := Format("1"); got != "ISBN 1" {
		t.Fatalf("Format() = %q", got)
	}
}
