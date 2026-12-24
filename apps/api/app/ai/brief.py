"""Analyst brief: code calculates, the model narrates, and every number is checked.

1. build_facts() computes the statistics from database rows.
2. Gemini writes sentences from those facts.
3. unsupported_numbers() looks for any figure or date that is not in the facts.
4. If a single one fails, the whole brief is dropped and a template is used instead.
"""

import json
import logging
import re
import uuid
from datetime import date
from statistics import median

from pydantic import BaseModel, ValidationError

from app.ai import gemini
from app.schemas import BriefOut, BriefSentence, ObservationOut, TimeseriesPoint

log = logging.getLogger("geopulse.ai")

MEANING = {
    "ndvi": "vegetation (higher means greener)",
    "ndwi": "open water (higher means wetter)",
    "ndbi": "built-up or bare ground (higher means more)",
}
PLAIN = {"ndvi": "Vegetation (NDVI)", "ndwi": "Open water (NDWI)", "ndbi": "Built-up or bare ground (NDBI)"}

SYSTEM = """You write a short brief about one area of land for a customer who is not technical.
Use only the JSON facts you are given.
Rules:
- 4 to 6 short sentences of plain English, starting with the most important point.
- Copy numbers and dates exactly as they appear. Never calculate, convert, round or estimate.
- Write numbers as digits and dates like "5 March 2026".
- Do not state causes. The data shows change, not why it happened. You may suggest what to check.
- An alert means "unusual for this area", not proof of damage. Mention that season affects the indices.
- observation_ids lists the "ref" of every observation a sentence relies on."""


class DraftSentence(BaseModel):
    text: str
    observation_ids: list[str]


class Draft(BaseModel):
    sentences: list[DraftSentence]


# --- 1. facts ---


def build_facts(
    observations: list[ObservationOut], series: dict[str, list[TimeseriesPoint]]
) -> tuple[dict, dict[str, uuid.UUID]]:
    """Statistics for the model, plus the map from short refs (o1, o2...) back to row ids.

    Short refs are used because models copy long UUIDs unreliably. The area's name is left out
    on purpose: it is free text from a user and the brief does not need it.
    """
    used = [o for o in observations if o.used]
    refs = {o.id: f"o{i}" for i, o in enumerate(used, start=1)}

    def point(p: TimeseriesPoint) -> dict:
        return {"ref": refs[p.observation_id], "date": p.date.isoformat(), "value": round(p.value, 2)}

    indices, alerts = {}, []
    for name, points in series.items():
        if not points:
            continue
        indices[name] = {
            "meaning": MEANING[name],
            "median": round(median(p.value for p in points), 2),
            "first": point(points[0]),
            "latest": point(points[-1]),
            "lowest": point(min(points, key=lambda p: p.value)),
            "highest": point(max(points, key=lambda p: p.value)),
            # Computed here so the model has no reason to do the subtraction itself.
            "change_first_to_latest": round(round(points[-1].value, 2) - round(points[0].value, 2), 2),
        }
        alerts += [
            {
                "index": name,
                **point(p),
                "typical_value": round(p.baseline_median, 2),
                "direction": "above usual" if p.z_score > 0 else "below usual",
                "strength": round(abs(p.z_score), 1),
            }
            for p in points
            if p.is_alert
        ]

    facts = {
        "observations_used": len(used),
        "scenes_rejected_for_cloud": len(observations) - len(used),
        "alert_count": len(alerts),
        "indices": indices,
        "alerts": sorted(alerts, key=lambda a: -a["strength"])[:6],
        "observations": [
            {
                "ref": refs[o.id],
                "date": o.date.isoformat(),
                "ndvi": round(o.ndvi, 2),
                "ndwi": round(o.ndwi, 2),
                "ndbi": round(o.ndbi, 2),
                "usable_percent": round(o.valid_fraction * 100),
            }
            for o in used
        ],
    }
    return facts, {ref: row_id for row_id, ref in refs.items()}


# --- 3. the faithfulness check ---

MONTH_NAMES = "january february march april may june july august september october november december".split()
_MONTH = "(" + "|".join(f"{m}|{m[:3]}" for m in MONTH_NAMES) + r")\.?"
_YEAR = r"((?:19|20)\d{2})"
DATE_PATTERNS = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), "ymd"),
    (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH},?\s+{_YEAR}\b", re.I), "dmy"),
    (re.compile(rf"\b{_MONTH}\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+{_YEAR}\b", re.I), "mdy"),
    (re.compile(rf"\b{_MONTH}\s+{_YEAR}\b", re.I), "my"),
]
NUMBER = re.compile(r"(?:(?<=[\s(])|^)[-−+]?\d+(?:,\d{3})*(?:\.\d+)?|\d+(?:,\d{3})*(?:\.\d+)?")
NUMBER_WORDS = "two three four five six seven eight nine ten eleven twelve".split()
WORDS = re.compile(rf"\b({'|'.join(NUMBER_WORDS)})\b", re.I)
PRODUCT_NAME = re.compile(r"sentinel[-\s]?2", re.I)


def _collect(value, dates: set[date], numbers: set[float]) -> None:
    """Gather every date and number in the facts."""
    if isinstance(value, dict):
        for item in value.values():
            _collect(item, dates, numbers)
    elif isinstance(value, list):
        for item in value:
            _collect(item, dates, numbers)
    elif isinstance(value, str):
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            dates.add(date.fromisoformat(value))
    elif isinstance(value, int | float):
        numbers.add(float(value))


def _month_number(name: str) -> int:
    return [m[:3] for m in MONTH_NAMES].index(name[:3].lower()) + 1


def unsupported_numbers(text: str, facts: dict) -> list[str]:
    """Every date or number in the text that does not appear in the facts."""
    dates: set[date] = set()
    numbers: set[float] = set()
    _collect(facts, dates, numbers)
    bad: list[str] = []

    text = PRODUCT_NAME.sub(" ", text)  # the 2 in "Sentinel-2" is a name, not a figure

    # Whole dates are checked as dates and removed, so a stray day number cannot excuse a count.
    for pattern, kind in DATE_PATTERNS:

        def check(match: re.Match, kind: str = kind) -> str:
            g = match.groups()
            if kind == "my":
                known = any((d.year, d.month) == (int(g[1]), _month_number(g[0])) for d in dates)
            else:
                year, month, day = {
                    "ymd": lambda: (int(g[0]), int(g[1]), int(g[2])),
                    "dmy": lambda: (int(g[2]), _month_number(g[1]), int(g[0])),
                    "mdy": lambda: (int(g[2]), _month_number(g[0]), int(g[1])),
                }[kind]()
                known = any((d.year, d.month, d.day) == (year, month, day) for d in dates)
            if not known:
                bad.append(match[0])
            return " "

        text = pattern.sub(check, text)

    years = {float(d.year) for d in dates}
    for match in NUMBER.finditer(text):
        token = match[0].replace(",", "").replace("−", "-")
        value = float(token)
        decimals = len(token.partition(".")[2])
        if token[0] in "+-":
            candidates = numbers
        else:  # "fell by 0.12" is a fair reading of a change of -0.12
            candidates = {abs(n) for n in numbers} | years
        if decimals == 0:  # a whole number must match a whole number: 1 is not "about 0.6"
            supported = value in candidates
        else:
            supported = any(abs(round(n, decimals) - value) < 1e-9 for n in candidates)
        if not supported:
            bad.append(match[0])

    for match in WORDS.finditer(text):
        if NUMBER_WORDS.index(match[0].lower()) + 2 not in numbers:
            bad.append(match[0])
    return bad


def check_draft(raw: str, facts: dict, refs: dict[str, uuid.UUID]) -> list[BriefSentence] | None:
    """Accept the model's draft only if all of its numbers and references are real."""
    try:
        draft = Draft.model_validate_json(raw)
    except ValidationError:
        return None
    sentences = [s for s in draft.sentences if s.text.strip()]
    if not sentences:
        return None
    for sentence in sentences:
        bad = unsupported_numbers(sentence.text, facts)
        if bad or not all(ref in refs for ref in sentence.observation_ids):
            log.warning("brief rejected, unsupported: %s", bad or "observation reference")
            return None
    return [
        BriefSentence(text=s.text.strip(), observation_ids=list(dict.fromkeys(refs[r] for r in s.observation_ids)))
        for s in sentences
    ]


# --- 4. the template fallback ---


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def template_brief(facts: dict, refs: dict[str, uuid.UUID]) -> list[BriefSentence]:
    observations = facts["observations"]
    rows = "observation" if len(observations) == 1 else "observations"
    out = [
        (
            f"This brief covers {len(observations)} clear {rows} from {_day(observations[0]['date'])} "
            f"to {_day(observations[-1]['date'])}.",
            [observations[0]["ref"], observations[-1]["ref"]],
        )
    ]
    for name, stats in facts["indices"].items():
        latest, low, high = stats["latest"], stats["lowest"], stats["highest"]
        out.append(
            (
                f"{PLAIN[name]} was last measured at {latest['value']:.2f} on {_day(latest['date'])}, against "
                f"a typical {stats['median']:.2f}, and ranged from {low['value']:.2f} to {high['value']:.2f}.",
                [latest["ref"], low["ref"], high["ref"]],
            )
        )
    for alert in facts["alerts"][:3]:
        out.append(
            (
                f"{PLAIN[alert['index']]} was {alert['direction']} on {_day(alert['date'])}, at {alert['value']:.2f} "
                f"against a typical {alert['typical_value']:.2f}.",
                [alert["ref"]],
            )
        )
    if not facts["alerts"]:
        out.append(("No observation was unusual enough to raise an alert.", []))
    out.append(("These indices change with the seasons, so check the site before acting on a single reading.", []))
    return [BriefSentence(text=text, observation_ids=list(dict.fromkeys(refs[r] for r in ids))) for text, ids in out]


def write_brief(observations: list[ObservationOut], series: dict[str, list[TimeseriesPoint]]) -> BriefOut:
    facts, refs = build_facts(observations, series)
    note = "The AI writer is unavailable, so this brief was built from a fixed template."
    try:
        raw = gemini.generate_json(SYSTEM, json.dumps(facts), Draft)
        sentences = check_draft(raw, facts, refs)
        if sentences:
            return BriefOut(source="gemini", sentences=sentences)
        note = "The AI draft contained a figure we could not trace, so a fixed template was used instead."
    except gemini.GeminiUnavailable:
        pass
    return BriefOut(source="template", note=note, sentences=template_brief(facts, refs))
