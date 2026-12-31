package com.example.shop;

import java.util.ArrayList;
import java.util.List;

public class Cart {
    private static final int MAX_ITEMS = 50;
    private final List<Long> prices = new ArrayList<>();

    public void addItem(long price) {
        if (prices.size() < MAX_ITEMS) {
            prices.add(price);
        }
    }

    public long total() {
        return Prices.INSTANCE.sum(prices);
    }
}
