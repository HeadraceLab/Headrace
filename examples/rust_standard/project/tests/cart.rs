use shop::cart::Cart;

#[test]
fn total_adds_the_prices_with_vat() {
    let mut cart = Cart::default();
    cart.add(40);
    cart.add(40);
    assert_eq!(cart.total(), 100);
}
