"""Balances of the accounts of a ledger"""
from ledger.entries import Entry


def balance_of(entries: list[Entry], account: str) -> int:
    return sum(entry.amount for entry in entries if entry.account == account)
