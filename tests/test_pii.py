from rda.pii import find_pii
from rda.synth import generate


def test_finds_every_generated_format():
    c = generate(n_customers=10).customers[3]
    found = find_pii(f"call {c[4]} or write {c[5]}, tax id {c[6]}, paid from ACCT-1234")
    assert set(found) == {"phone", "email", "tax_id", "bank_account"}


def test_amounts_and_dates_are_not_contact_data():
    assert find_pii("Invoiced net 1,234,567.89 between 2026-11-01 and 2026-11-07 (412 invoices).") == {}
