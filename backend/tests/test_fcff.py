import pytest

from app.valuation.service import _observed_fcff


class Panel:
    periods = [None]

    def __init__(self, **values):
        self.values = values

    def get(self, item, i):
        return self.values.get(item)


BASE = dict(operating_cash_flow=100.0, capex=30.0, interest_expense=20.0)


@pytest.mark.parametrize("extra,expected", [
    ({"interest_paid_operating": 0.0, "other_lt_asset_purchases": 10.0}, 60.0),
    ({"interest_paid_operating": 20.0, "other_lt_asset_purchases": 0.0}, 85.0),
    ({}, 85.0),
])
def test_observed_fcff(extra, expected):
    assert _observed_fcff(Panel(**BASE, **extra), 0, 0.25) == pytest.approx(expected)


def test_observed_fcff_missing_capex():
    assert _observed_fcff(Panel(operating_cash_flow=1.0), 0, 0.25) is None


@pytest.mark.parametrize("extra,expected", [
    ({"lease_payments": 10.0, "lease_liabilities": 50.0}, 75.0),
    ({"lease_payments": 10.0}, 85.0),  # sin la deuda no se ajusta
    ({"lease_liabilities": 50.0}, 85.0),
])
def test_observed_fcff_leases(extra, expected):
    assert _observed_fcff(Panel(**BASE, **extra), 0, 0.25) == pytest.approx(expected)


@pytest.mark.parametrize("in_operating,expected", [(0.0, 56.0), (20.0, 72.0)])
def test_observed_fcff_lease_interest(in_operating, expected):
    panel = Panel(**BASE, lease_payments=10.0, lease_liabilities=50.0, lease_interest=4.0,
                  interest_paid_operating=in_operating)
    assert _observed_fcff(panel, 0, 0.25) == pytest.approx(expected)
