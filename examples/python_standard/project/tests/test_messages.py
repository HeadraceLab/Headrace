from greeting.messages import Greeter


def test_greet_uses_the_salutation():
    assert Greeter("Hi").greet("Ada", "Lovelace") == "Hi, Ada Lovelace!"
