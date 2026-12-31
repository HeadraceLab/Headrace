using Shop;
using Xunit;

namespace Shop.Tests;

public class CartTests
{
    [Fact]
    public void TotalAddsThePricesWithVat()
    {
        var cart = new Cart();
        cart.AddItem(40);
        cart.AddItem(40);
        Assert.Equal(100, cart.Total());
    }
}
