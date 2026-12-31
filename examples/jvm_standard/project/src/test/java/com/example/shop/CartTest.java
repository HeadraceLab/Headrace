package com.example.shop;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class CartTest {
    @Test
    void totalAddsThePrices() {
        Cart cart = new Cart();
        cart.addItem(3);
        cart.addItem(4);
        assertEquals(7, cart.total());
    }
}
