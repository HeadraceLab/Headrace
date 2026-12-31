// Wrong on purpose: a name that breaks the Go naming conventions. The finding comes from Go's built-in default
// styles, which apply with or without a rules file, so it is the same without one. What the template go_standard
// adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can change them, and
// in a project of several language families it writes the go family's rules into .headrace/rules.go.yaml.
package shop

// apply_discount lowers a price by a percentage.
func apply_discount(cents, percent int) int {
	return cents * (100 - percent) / 100
}
