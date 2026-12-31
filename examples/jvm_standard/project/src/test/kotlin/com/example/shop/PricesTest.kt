package com.example.shop

import kotlin.test.Test
import kotlin.test.assertEquals

class PricesTest {
    @Test
    fun sumAddsThePrices() {
        assertEquals(9L, Prices.sum(listOf(4L, 5L)))
    }
}
