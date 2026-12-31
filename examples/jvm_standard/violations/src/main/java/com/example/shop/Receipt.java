// Wrong on purpose: a name that breaks the Java and Kotlin naming conventions. The finding comes from Java and
// Kotlin's built-in default styles, which apply with or without a rules file, so it is the same without one.
// What the template jvm_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where
// the project can change them, and in a project of several language families it writes the jvm family's rules
// into .headrace/rules.jvm.yaml.
package com.example.shop;

public class Receipt {
    public String print_total(Cart cart) {
        return "Total: " + cart.total();
    }
}
