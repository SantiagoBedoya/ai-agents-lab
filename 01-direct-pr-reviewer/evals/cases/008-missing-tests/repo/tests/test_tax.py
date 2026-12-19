from src.tax import apply_tax


def test_apply_tax():
    assert apply_tax(100, 0.1) == 110
