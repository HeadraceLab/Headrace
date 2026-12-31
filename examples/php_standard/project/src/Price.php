<?php

declare(strict_types=1);

namespace Example\Shop;

final class Price
{
    public static function withVat(int $cents, int $vatPercent): int
    {
        return intdiv($cents * (100 + $vatPercent), 100);
    }
}
