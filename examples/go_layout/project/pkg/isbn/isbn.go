// Package isbn formats book numbers.
package isbn

// Format writes an ISBN-13 with its prefix.
func Format(digits string) string {
	return "ISBN " + digits
}
