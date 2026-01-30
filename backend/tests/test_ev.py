from app.ev import compute_ev


def test_compute_ev_golden_vector():
    weights = {"impact": 0.4, "reach": 0.35, "confidence": 0.25}
    scores = {"impact": 5, "reach": 4, "confidence": 3}
    ev, numerator, components = compute_ev(scores, effort=2, weights=weights)
    assert numerator == 4.069952
    assert ev == 2.034976
    assert len(components) == 3


def test_compute_ev_all_ones():
    weights = {"impact": 0.4, "reach": 0.35, "confidence": 0.25}
    scores = {"impact": 1, "reach": 1, "confidence": 1}
    ev, numerator, _ = compute_ev(scores, effort=5, weights=weights)
    assert numerator == 1.0
    assert ev == 0.2
