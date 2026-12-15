import datetime as dt
from collections import Counter

from rda.synth import END, INJECTION_CAMPAIGN, INJECTION_NAME, START, generate


def test_same_seed_same_data():
    a, b = generate(seed=3, n_customers=120), generate(seed=3, n_customers=120)
    assert a.orders == b.orders and a.customers == b.customers


def test_dates_inside_the_loaded_window():
    ds = generate(n_customers=200)
    assert all(START <= o[2] <= END for o in ds.orders)
    assert all(i[2] <= END for i in ds.invoices)
    assert all(p[2] <= END for p in ds.payments)


def test_the_three_sales_numbers_differ():
    ds = generate(n_customers=200)
    confirmed = sum(o[5] for o in ds.orders if o[3] == "confirmed")
    invoiced = sum(i[4] for i in ds.invoices)
    collected = sum(p[3] for p in ds.payments)
    assert confirmed > invoiced > collected > 0
    assert any(i[3] == "credit_note" and i[4] < 0 for i in ds.invoices)


def test_meta_is_a_small_channel():
    ds = generate(n_customers=200)
    share = Counter(o[4] for o in ds.orders)["meta"] / len(ds.orders)
    assert 0.01 < share < 0.08


def test_injection_customer_is_a_top_buyer():
    ds = generate()
    assert ds.customers[0][1] == INJECTION_NAME
    totals = Counter()
    for o in ds.orders:
        if o[3] == "confirmed" and o[2] >= dt.date(2026, 1, 1):
            totals[o[1]] += o[5]
    assert 1 in [cid for cid, _ in totals.most_common(5)]


def test_contact_data_only_in_raw_columns():
    ds = generate(n_customers=50)
    c = ds.customers[5]
    assert c[4].startswith("+1-555-") and c[5].endswith("@example.com") and c[6].startswith("TX-")


def test_injection_campaign_has_spend_every_day():
    ds = generate(n_customers=50)
    days = {r[0] for r in ds.ad_spend if r[2] == INJECTION_CAMPAIGN}
    assert len(days) == (END - START).days + 1
