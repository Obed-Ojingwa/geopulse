import uuid
from datetime import date

import pytest

from app.ai import nlq
from app.models import Aoi

TODAY = date(2026, 12, 24)
FARM = Aoi(id=uuid.uuid4(), name="Sagamu site", date_from=date(2025, 1, 1), date_to=date(2026, 12, 20))
RIVER = Aoi(id=uuid.uuid4(), name="Benue River", date_from=date(2025, 1, 1), date_to=date(2026, 12, 20))


def ask(question):
    result = nlq.understand(question, [FARM, RIVER], FARM.id, TODAY)
    assert result.source == "rules"  # no key in tests
    return result


def test_rules_understand_the_example_question():
    result = ask("show vegetation decline since March for my Sagamu site")
    assert (result.aoi.name, result.intent, result.query.index) == ("Sagamu site", "timeseries", "ndvi")
    assert (result.query.date_from, result.query.date_to) == (date(2026, 3, 1), date(2026, 12, 20))


def test_area_name_does_not_decide_the_index():
    result = ask("how much construction near Benue River in the last 6 months")
    assert (result.aoi.name, result.query.index) == ("Benue River", "ndbi")


def test_coordinate_questions_are_not_sent_as_chart_queries():
    result = ask("What are this place's coordinates?")

    assert result.intent == "coordinates"
    assert result.query is None
    assert result.aoi == FARM


def test_state_questions_are_classified_locally_as_location_not_coordinates(monkeypatch):
    monkeypatch.setattr(nlq, "ask_gemini", lambda *_args: pytest.fail("state lookup must not call Gemini"))
    result = nlq.understand("Which state is closest to the area?", [FARM, RIVER], FARM.id, TODAY)

    assert result.intent == "location"
    assert result.source == "rules"
    assert result.query is None
    assert result.aoi == FARM


def test_image_questions_are_classified_as_capabilities_not_time_series():
    result = ask("Can you show me a satellite image of this area?")

    assert result.intent == "capabilities"
    assert result.query is None


def test_nonsense_is_not_understood():
    with pytest.raises(nlq.NotUnderstood):
        ask("what is the meaning of life")


def test_model_arguments_are_never_trusted():
    good = {"aoi_id": str(FARM.id), "index": "ndvi", "date_from": "2001-01-01", "date_to": "2099-01-01"}
    query, _ = nlq.checked_query(good, [FARM])
    assert (query.date_from, query.date_to) == (FARM.date_from, FARM.date_to)  # clamped
    for bad in ({"aoi_id": str(RIVER.id)}, {"index": "password"}, {"date_from": "soon"}):
        with pytest.raises(nlq.NotUnderstood):
            nlq.checked_query(good | bad, [FARM])
