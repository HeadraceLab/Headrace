"""Greeting messages"""
from greeting.names import display_name


class Greeter:
    def __init__(self, salutation: str = "Hello"):
        self.salutation = salutation

    def greet(self, first: str, last: str = "") -> str:
        return f"{self.salutation}, {display_name(first, last)}!"
