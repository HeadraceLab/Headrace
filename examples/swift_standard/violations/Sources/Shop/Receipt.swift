// Wrong on purpose: a name that breaks the Swift naming conventions. The finding comes from Swift's built-in
// default styles, which apply with or without a rules file, so it is the same without one. What the template
// swift_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
// change them, and in a project of several language families it writes the swift family's rules into
// .headrace/rules.swift.yaml.
public struct Receipt {
    public func print_total(of cart: Cart) -> String {
        "Total: \(cart.total())"
    }
}
