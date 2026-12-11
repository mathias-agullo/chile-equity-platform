from app.valuation.notes import review_notes


def test_manual_note_expires_with_new_year():
    assert review_notes("CENCOSUD.SN", 2025, [])
    assert not review_notes("CENCOSUD.SN", 2026, [])


def test_falling_flow_note():
    assert review_notes("X", 2025, [3.0, 2.0, 1.0])
    assert not review_notes("X", 2025, [1.0, 3.0, 2.0])
    assert not review_notes("X", 2025, [None, 2.0, 1.0])
