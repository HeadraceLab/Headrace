namespace Shop;

public static class Price
{
    public static int WithVat(int cents, int vatPercent) => cents * (100 + vatPercent) / 100;
}
