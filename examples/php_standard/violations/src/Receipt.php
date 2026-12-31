<?php

// Wrong on purpose: a name that breaks the PHP naming conventions. The finding comes from PHP's built-in default
// styles, which apply with or without a rules file, so it is the same without one. What the template
// php_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
// change them, and in a project of several language families it writes the php family's rules into
// .headrace/rules.php.yaml.

declare(strict_types=1);

namespace Example\Shop;

final class Receipt
{
    public function print_total(Cart $cart): string
    {
        return 'Total: ' . $cart->total();
    }
}
