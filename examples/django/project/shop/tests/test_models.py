from shop.models import Product


def test_a_product_shows_its_name():
    assert str(Product(name="tea", price=3)) == "tea"
