"""Shadow comparator module.

Compares production vs shadow engine routing results for a given bar,
classifying divergences as critical (routing decision changed) or
non-critical (metadata differences only).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any


CRITICAL_COMPARISON_FIELDS: list[str] = [
    "orb_eligible",
    "crt_eligible",
    "orb_phase",
    "crt_phase",
    "route_phase",
    "surfaced_strategies",
    "suppression_reason",
]

NON_CRITICAL_FIELDS: list[str] = [
    "alert_id",
    "surfaced_at",
    "decision_payload",
]


@dataclass
class FieldDivergence:
    field: str
    production_value: Any
    shadow_value: Any
    is_critical: bool


@dataclass
class ShadowComparisonResult:
    raw_bar_id: int
    session_day: date
    run_id: str
    verdict: str  # "MATCH" or "DIVERGE"
    has_critical_divergence: bool
    critical_divergences: list[FieldDivergence] = field(default_factory=list)
    non_critical_divergences: list[FieldDivergence] = field(default_factory=list)
    comparison_json: dict = field(default_factory=dict)


def compare_bar_results(
    raw_bar_id: int,
    session_day: date,
    run_id: str,
    prod: dict,
    shadow: dict,
) -> ShadowComparisonResult:
    """Compare production and shadow engine results for a single bar.

    Args:
        raw_bar_id: The market bar ID being compared.
        session_day: The trading session date.
        run_id: UUID4 string identifying the replay run.
        prod: Result dict from the production engine /ingest/last endpoint.
        shadow: Result dict from the shadow engine /ingest/last endpoint.

    Returns:
        ShadowComparisonResult with verdict MATCH or DIVERGE and per-field breakdown.
    """
    critical_divergences: list[FieldDivergence] = []
    non_critical_divergences: list[FieldDivergence] = []
    fields_breakdown: dict[str, dict] = {}

    for f in CRITICAL_COMPARISON_FIELDS:
        prod_val = prod.get(f)
        shadow_val = shadow.get(f)
        matches = prod_val == shadow_val
        fields_breakdown[f] = {
            "production": prod_val,
            "shadow": shadow_val,
            "match": matches,
            "critical": True,
        }
        if not matches:
            critical_divergences.append(
                FieldDivergence(
                    field=f,
                    production_value=prod_val,
                    shadow_value=shadow_val,
                    is_critical=True,
                )
            )

    for f in NON_CRITICAL_FIELDS:
        prod_val = prod.get(f)
        shadow_val = shadow.get(f)
        matches = prod_val == shadow_val
        fields_breakdown[f] = {
            "production": prod_val,
            "shadow": shadow_val,
            "match": matches,
            "critical": False,
        }
        if not matches:
            non_critical_divergences.append(
                FieldDivergence(
                    field=f,
                    production_value=prod_val,
                    shadow_value=shadow_val,
                    is_critical=False,
                )
            )

    has_critical = len(critical_divergences) > 0
    verdict = "DIVERGE" if has_critical else "MATCH"

    comparison_json = {
        "fields": fields_breakdown,
        "critical_divergence_count": len(critical_divergences),
        "non_critical_divergence_count": len(non_critical_divergences),
    }

    return ShadowComparisonResult(
        raw_bar_id=raw_bar_id,
        session_day=session_day,
        run_id=run_id,
        verdict=verdict,
        has_critical_divergence=has_critical,
        critical_divergences=critical_divergences,
        non_critical_divergences=non_critical_divergences,
        comparison_json=comparison_json,
    )
