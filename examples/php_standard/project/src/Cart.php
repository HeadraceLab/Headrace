<?php

declare(strict_types=1);

namespace Example\Shop;

final class Cart
{
    public const VAT_PERCENT = 25;

    /** @var list<int> */
    private array $prices = [];

    public function addItem(int $cents): void
    {
        $this->prices[] = $cents;
    }

    public function total(): int
    {
        return intdiv(array_sum($this->prices) * (100 + self::VAT_PERCENT), 100);
    }
}
