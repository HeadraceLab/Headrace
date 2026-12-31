from ledger.balance import balance_of
from ledger.entries import make_entry


def test_balance_of_adds_the_entries_of_one_account():
    entries = [make_entry("cash", 5), make_entry("cash", -2), make_entry("bank", 7)]
    assert balance_of(entries, "cash") == 3
