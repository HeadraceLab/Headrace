import XCTest
@testable import Shop

final class CartTests: XCTestCase {
    func testTotalAddsThePricesWithVat() {
        var cart = Cart()
        cart.addItem(cents: 40)
        cart.addItem(cents: 40)
        XCTAssertEqual(cart.total(), 100)
    }
}
