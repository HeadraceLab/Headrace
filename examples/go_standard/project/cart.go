// Package shop keeps a shopping cart.
package shop

// Cart holds the prices of the items in cents.
type Cart struct {
	prices []int
}

// Add puts an item into the cart.
func (c *Cart) Add(price int) {
	c.prices = append(c.prices, price)
}

// Total is the sum of the prices with VAT.
func (c *Cart) Total() int {
	sum := 0
	for _, p := range c.prices {
		sum += p
	}
	return withVat(sum)
}
