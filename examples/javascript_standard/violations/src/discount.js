// Wrong on purpose: a name that breaks the JavaScript naming conventions. The finding comes from JavaScript's
// built-in default styles, which apply with or without a rules file, so it is the same without one. What the
// template javascript_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the
// project can change them, and in a project of several language families it writes the js family's rules into
// .headrace/rules.js.yaml.
export function apply_discount(amount, percent) {
  return amount * (1 - percent / 100);
}
