from datetime import date, timedelta

from app.analytics.alerts import assess


def series(values, start=date(2025, 1, 1), step=10):
    return [(start + timedelta(days=step * i), v) for i, v in enumerate(values)]


STEADY = [0.60, 0.62, 0.61, 0.59, 0.60, 0.61, 0.58, 0.60, 0.62, 0.61]


def test_one_outlier_gives_exactly_one_alert():
    results = assess(series(STEADY[:5] + [0.20] + STEADY[5:]))
    alerts = [i for i, r in enumerate(results) if r and r.is_alert]
    assert alerts == [5]
    assert results[5].direction == "decrease"
    assert results[5].low > 0.20


def test_short_or_flat_history_gives_no_verdict():
    assert assess(series(STEADY[:7])) == [None] * 7
    assert assess(series([0.5] * 10)) == [None] * 10


def test_two_years_of_data_compare_with_the_same_month():
    # Five Januaries at 0.3 and Julys at 0.7: normal seasons, so no January should be flagged.
    points = []
    for year in range(2021, 2025):
        for day in (3, 13, 23):
            wobble = (year - 2020) * 0.01 + day * 0.0005
            points += [(date(year, 1, day), 0.3 + wobble), (date(year, 7, day), 0.7 + wobble)]
    points.sort()
    results = assess(points)
    assert {r.baseline for r in results} == {"seasonal"}
    january = [r for (d, _), r in zip(points, results, strict=True) if d.month == 1]
    assert all(r.median < 0.4 for r in january)
