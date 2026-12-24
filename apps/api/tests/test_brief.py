import json
import uuid
from datetime import date, timedelta

import pytest

from app.ai import brief, gemini
from app.schemas import ObservationOut, TimeseriesPoint


@pytest.fixture
def data():
    values = [0.61, 0.62, 0.60, 0.59, 0.20]
    observations, points = [], []
    for i, value in enumerate(values):
        row, day = uuid.uuid4(), date(2026, 3, 5) + timedelta(days=10 * i)
        observations.append(
            ObservationOut(
                id=row, date=day, stac_id=f"s{i}", mgrs_tile="31NEH", cloud_cover=5, valid_fraction=0.873,
                used=True, ndvi=value, ndwi=-0.5, ndbi=-0.1,
            )
        )  # fmt: skip
        points.append(
            TimeseriesPoint(
                observation_id=row, date=day, value=value, valid_fraction=0.873, baseline_median=0.6,
                expected_low=0.5, expected_high=0.7, z_score=-9.0 if value == 0.20 else 0.1,
                baseline="history", is_alert=value == 0.20,
            )
        )  # fmt: skip
    return observations, {"ndvi": points}


@pytest.mark.parametrize(
    "text",
    [
        "Vegetation measured 0.20 on 14 April 2026.",
        "Vegetation fell by 0.41 between March 5, 2026 and April 2026.",
        "The change was -0.41 across 5 observations, with 87% of the area visible.",
        "Sentinel-2 raised 1 alert in 2026.",
    ],
)
def test_true_figures_are_accepted(data, text):
    facts, _ = brief.build_facts(*data)
    assert brief.unsupported_numbers(text, facts) == []


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("Vegetation fell by 67%.", "67"),
        ("NDVI reached 0.95.", "0.95"),
        ("NDVI was -0.20.", "-0.20"),
        ("This was seen on 15 April 2026.", "15 April 2026"),
        ("It started in June 2026.", "June 2026"),
        ("There were 14 alerts.", "14"),  # 14 is a day in the data, not a count
        ("There were seven alerts.", "seven"),
        ("NDVI0.95 was seen.", "0.95"),
    ],
)
def test_invented_figures_are_caught(data, text, bad):
    facts, _ = brief.build_facts(*data)
    assert brief.unsupported_numbers(text, facts) == [bad]


def reply(monkeypatch, text, ids):
    raw = json.dumps({"sentences": [{"text": text, "observation_ids": ids}]})
    monkeypatch.setattr(gemini, "generate_json", lambda *_: raw)


def test_good_draft_is_used_and_linked_to_rows(data, monkeypatch):
    reply(monkeypatch, "Vegetation dropped to 0.20 on 14 April 2026.", ["o5"])
    result = brief.write_brief(*data)
    assert result.source == "gemini"
    assert result.sentences[0].observation_ids == [data[0][4].id]


@pytest.mark.parametrize(("text", "ids"), [("NDVI was 0.99.", ["o5"]), ("Vegetation dropped.", ["o99"])])
def test_bad_draft_falls_back_to_the_template(data, monkeypatch, text, ids):
    reply(monkeypatch, text, ids)
    result = brief.write_brief(*data)
    assert result.source == "template" and "could not trace" in result.note


def test_template_works_without_gemini_and_passes_its_own_check(data):
    result = brief.write_brief(*data)  # no GEMINI_API_KEY in tests
    facts, _ = brief.build_facts(*data)
    assert result.source == "template"
    assert all(brief.unsupported_numbers(s.text, facts) == [] for s in result.sentences)
    assert any("below usual" in s.text for s in result.sentences)
