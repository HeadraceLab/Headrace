"""Ledger entries"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    account: str
    amount: int


def make_entry(account: str, amount: int) -> Entry:
    return Entry(account=account, amount=amount)
