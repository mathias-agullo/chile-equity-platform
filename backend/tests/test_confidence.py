from app.valuation.notes import confidence


def test_confidence_levels():
    assert confidence("ENELCHILE.SN", 2025, 100, 90, 110) == "no_concluyente"
    assert confidence("ENELCHILE.SN", 2026, 100, 90, 110) == "orientativa"  # la revisión venció
    assert confidence("X", 2025, 100, 50, 200) == "no_concluyente"  # rango demasiado ancho
    assert confidence("X", 2025, 100, None, 90) == "orientativa"
