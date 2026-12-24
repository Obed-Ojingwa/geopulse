"""Change detection: how unusual is each observation against the AOI's own history?

We use median and MAD (median absolute deviation) instead of mean and standard deviation,
because one cloudy or burnt outlier would drag a mean towards itself and hide the change.
"""

from dataclasses import dataclass
from datetime import date
from statistics import median

Z_THRESHOLD = 2.5
MIN_HISTORY = 8
SEASONAL_SPAN_DAYS = 730
MIN_SEASONAL = 5  # same-month samples from other years needed to trust a seasonal baseline
MAD_TO_SIGMA = 1.4826  # scales MAD so it reads like a standard deviation


@dataclass(frozen=True)
class Assessment:
    """Where a value sits against its baseline."""

    median: float
    low: float  # below this the value is flagged
    high: float  # above this the value is flagged
    z_score: float
    baseline: str  # "seasonal" or "history"

    @property
    def is_alert(self) -> bool:
        return abs(self.z_score) > Z_THRESHOLD

    @property
    def direction(self) -> str:
        return "increase" if self.z_score > 0 else "decrease"


def assess(series: list[tuple[date, float]]) -> list[Assessment | None]:
    """Assess every point of a date-sorted series. None means there is too little history."""
    if len(series) < MIN_HISTORY:
        return [None] * len(series)

    two_years = (series[-1][0] - series[0][0]).days >= SEASONAL_SPAN_DAYS
    everything = [value for _, value in series]
    results = []
    for day, value in series:
        baseline, kind = everything, "history"
        if two_years:
            same_month = [v for d, v in series if d.month == day.month and d.year != day.year]
            if len(same_month) >= MIN_SEASONAL:
                baseline, kind = same_month, "seasonal"
        results.append(_compare(value, baseline, kind))
    return results


def _compare(value: float, baseline: list[float], kind: str) -> Assessment | None:
    centre = median(baseline)
    sigma = MAD_TO_SIGMA * median(abs(v - centre) for v in baseline)
    if sigma == 0:  # a perfectly flat history gives no scale to judge change by
        return None
    margin = Z_THRESHOLD * sigma
    return Assessment(centre, centre - margin, centre + margin, (value - centre) / sigma, kind)
