public enum Price {
    public static func withVat(_ cents: Int, percent: Int) -> Int {
        cents * (100 + percent) / 100
    }
}
