<?php

declare(strict_types=1);

namespace Example\Shop\Tests;

use Example\Shop\Cart;
use PHPUnit\Framework\TestCase;

final class CartTest extends TestCase
{
    public function testTotalAddsThePricesWithVat(): void
    {
        $cart = new Cart();
        $cart->addItem(40);
        $cart->addItem(40);
        $this->assertSame(100, $cart->total());
    }
}
