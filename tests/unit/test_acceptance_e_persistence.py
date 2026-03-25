"""
Acceptance tests E1-E3: Persistence and audit trail structural contracts.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  E1 - Every processed bar creates a reconstructable audit trail (FK chain)
  E2 - Suppressed paths are persisted (routing_outcome columns capture suppression)
  E3 - Delivery lifecycle shape is persisted (AlertDeliveryAttempt columns)
"""
import os
import sys


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, WORKSPACE_ROOT)

from services.shared.db.models import AlertDeliveryAttempt
from services.shared.db.models import AlertEvent
from services.shared.db.models import MarketBar
from services.shared.db.models import RoutingOutcome
from services.shared.db.models import SessionSnapshot
from services.shared.db.models import StrategyDecision


def _column_names(model_class) -> set[str]:
    return {col.name for col in model_class.__table__.columns}


def _fk_column_names(model_class) -> set[str]:
    """Return the column names that have at least one ForeignKey."""
    fk_cols = set()
    for col in model_class.__table__.columns:
        if col.foreign_keys:
            fk_cols.add(col.name)
    return fk_cols


class TestE_PersistenceAndAudit:
    """E1-E3: DB model structural contracts - FK chains, suppression columns, delivery lifecycle."""

    def test_e1_reconstructable_audit_trail(self):
        """E1: FK relationships exist to reconstruct bar->session->strategy->routing->alert chain."""
        # SessionSnapshot must reference MarketBar
        session_fks = _fk_column_names(SessionSnapshot)
        assert "market_bar_id" in session_fks, (
            "SessionSnapshot must have market_bar_id FK to market_bars"
        )

        # StrategyDecision must reference both SessionSnapshot and MarketBar
        decision_fks = _fk_column_names(StrategyDecision)
        assert "session_snapshot_id" in decision_fks, (
            "StrategyDecision must have session_snapshot_id FK"
        )
        assert "market_bar_id" in decision_fks, (
            "StrategyDecision must have market_bar_id FK"
        )

        # RoutingOutcome must reference both MarketBar and SessionSnapshot
        routing_fks = _fk_column_names(RoutingOutcome)
        assert "market_bar_id" in routing_fks, (
            "RoutingOutcome must have market_bar_id FK"
        )
        assert "session_snapshot_id" in routing_fks, (
            "RoutingOutcome must have session_snapshot_id FK"
        )

        # AlertEvent must reference MarketBar
        alert_fks = _fk_column_names(AlertEvent)
        assert "market_bar_id" in alert_fks, (
            "AlertEvent must have market_bar_id FK to enable bar->alert traceability"
        )

    def test_e2_suppressed_paths_persisted(self):
        """E2: RoutingOutcome has the columns needed to record suppression even when no alert fires."""
        routing_cols = _column_names(RoutingOutcome)
        required_suppression_cols = {
            "route_phase",
            "orb_phase",
            "crt_phase",
            "orb_eligible",
            "crt_eligible",
        }
        missing = required_suppression_cols - routing_cols
        assert not missing, (
            f"RoutingOutcome is missing suppression-path columns: {missing}"
        )

    def test_e3_delivery_lifecycle_persisted(self):
        """E3: AlertDeliveryAttempt has columns for the full delivery lifecycle shape."""
        delivery_cols = _column_names(AlertDeliveryAttempt)
        required_lifecycle_cols = {
            "attempt_number",
            "channel",
            "delivery_status",
            "provider_response",
            "attempted_at",
        }
        missing = required_lifecycle_cols - delivery_cols
        assert not missing, (
            f"AlertDeliveryAttempt is missing delivery lifecycle columns: {missing}"
        )
