namespace Shop;

public class Cart
{
    private const int VatPercent = 25;
    private readonly List<int> _prices = new();

    public void AddItem(int cents) => _prices.Add(cents);

    public int Total() => _prices.Sum() * (100 + VatPercent) / 100;
}
