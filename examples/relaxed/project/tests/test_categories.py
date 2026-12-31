from notes.categories import category_numbers


def test_every_category_has_a_number():
    assert len(category_numbers()) == 66
