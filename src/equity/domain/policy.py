from dataclasses import dataclass, field
from enum import StrEnum


class Action(StrEnum):
    BUY = "BUY"
    HOLD = "HOLD"
    SELL = "SELL"
    WAIT = "WAIT"


@dataclass(frozen=True)
class Evidence:
    fresh: bool
    model_approved: bool
    coverage_ok: bool
    owns_stock: bool = False
    probability_positive_absolute: float | None = None
    expected_absolute: float | None = None
    expected_excess: float | None = None
    probability_downside: float | None = None
    valuation_ok: bool | None = None
    confirmed_thesis_break: bool = False
    sources: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class Decision:
    action: Action
    reasons: tuple[str, ...]
    research_only: bool = True


def decide(e: Evidence) -> Decision:
    reasons = []
    if not e.fresh:
        reasons.append("Market inputs are missing or stale")
    if not e.model_approved:
        reasons.append("Model and policy have not been approved after independent evaluation")
    if not e.coverage_ok:
        reasons.append("Required evidence coverage is insufficient")
    values = (
        e.probability_positive_absolute,
        e.expected_absolute,
        e.expected_excess,
        e.probability_downside,
    )
    if any(x is None for x in values) or e.valuation_ok is None:
        reasons.append("Absolute return, downside or valuation evidence is missing")
    import math

    if any(x is not None and not math.isfinite(x) for x in values):
        reasons.append("Non-finite model evidence")
    if any(
        x is not None and not 0 <= x <= 1
        for x in (e.probability_positive_absolute, e.probability_downside)
    ):
        reasons.append("Invalid probability evidence")
    if reasons:
        return Decision(Action.WAIT, tuple(reasons))
    assert e.probability_downside is not None and e.expected_absolute is not None
    assert e.probability_positive_absolute is not None and e.expected_excess is not None
    if e.owns_stock and e.confirmed_thesis_break and e.sources:
        return Decision(Action.SELL, ("Confirmed thesis deterioration; review linked evidence",))
    if e.probability_downside > 0.35:
        return Decision(Action.WAIT, ("Elevated modeled downside requires further review",))
    if (
        e.probability_positive_absolute >= 0.65
        and e.expected_absolute > 0.02
        and e.expected_excess > 0
        and e.valuation_ok
    ):
        return Decision(
            Action.BUY,
            (
                "Absolute return, relative return, valuation and risk gates passed; research candidate",
            ),
        )
    return Decision(
        Action.HOLD if e.owns_stock else Action.WAIT,
        ("No sufficient new evidence to change exposure",),
    )
