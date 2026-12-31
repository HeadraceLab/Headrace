public struct Cart {
    static let vatPercent = 25
    private var prices: [Int] = []

    public init() {}

    public mutating func addItem(cents: Int) {
        prices.append(cents)
    }

    public func total() -> Int {
        prices.reduce(0, +) * (100 + Cart.vatPercent) / 100
    }
}
