from app.valuation.bank import excess_return_value


def test_excess_return():
    # ROE igual al costo del patrimonio: vale su valor libro.
    assert abs(excess_return_value(100, 0.10, 0.10, 0.02) - 100) < 1e-9
    assert excess_return_value(100, 0.18, 0.10, 0.02) == 200
    assert excess_return_value(100, 0.01, 0.10, 0.02) is None
    assert excess_return_value(100, 0.18, 0.025, 0.02) is None
