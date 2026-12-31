use crate::price::with_vat;

/// The prices of the items in a cart, in cents.
#[derive(Default)]
pub struct Cart {
    prices: Vec<u64>,
}

impl Cart {
    pub fn add(&mut self, cents: u64) {
        self.prices.push(cents);
    }

    pub fn total(&self) -> u64 {
        with_vat(self.prices.iter().sum())
    }
}
