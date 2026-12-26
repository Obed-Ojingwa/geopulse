from app.geo.boundaries import nigeria_states_at


def test_nigeria_state_lookup_uses_containing_polygon():
    assert nigeria_states_at(3.3792, 6.5244) == ["Lagos"]
    assert nigeria_states_at(3.65, 6.83) == ["Ogun"]


def test_nigeria_state_lookup_does_not_guess_outside_coverage():
    assert nigeria_states_at(0, 0) == []
