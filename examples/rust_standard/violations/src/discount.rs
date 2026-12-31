// Wrong on purpose: a name that breaks the Rust naming conventions. The finding comes from Rust's built-in
// default styles, which apply with or without a rules file, so it is the same without one. What the template
// rust_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
// change them, and in a project of several language families it writes the rust family's rules into
// .headrace/rules.rust.yaml.
/// A price lowered by a percentage.
pub fn ApplyDiscount(cents: u64, percent: u64) -> u64 {
    cents * (100 - percent) / 100
}
