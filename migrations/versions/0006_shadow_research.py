"""Append-only prospective predictions/outcome vintages and private signal-transition state."""

import sqlalchemy as sa
from alembic import op

revision = "0006_shadow_research"
down_revision = "0005_accounts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shadow_predictions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("batch_id", sa.String(36), nullable=False),
        sa.Column("symbol", sa.String(16), nullable=False),
        sa.Column("horizon", sa.Integer(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("entry_session", sa.Date()),
        sa.Column("exit_session", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("record", sa.JSON(), nullable=False),
        sa.UniqueConstraint("batch_id", "symbol", "horizon", name="uq_shadow_batch"),
    )
    op.create_index("ix_shadow_predictions_batch_id", "shadow_predictions", ["batch_id"])
    op.create_table(
        "shadow_settlements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "prediction_id", sa.String(36), sa.ForeignKey("shadow_predictions.id"), nullable=False
        ),
        sa.Column("bars_snapshot", sa.String(32), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.JSON(), nullable=False),
        sa.UniqueConstraint("prediction_id", "bars_snapshot", name="uq_shadow_outcome_vintage"),
    )
    op.create_index("ix_shadow_settlements_prediction_id", "shadow_settlements", ["prediction_id"])
    op.create_table(
        "portfolio_signal_states",
        sa.Column("portfolio_id", sa.String(36), sa.ForeignKey("portfolios.id"), primary_key=True),
        sa.Column("symbol", sa.String(16), primary_key=True),
        sa.Column("action", sa.String(8), nullable=False),
        sa.Column("source_version", sa.String(100), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    for table in ("shadow_predictions", "shadow_settlements"):
        op.execute(
            f"CREATE TRIGGER immutable_{table} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation()"
        )


def downgrade() -> None:
    for table in ("portfolio_signal_states", "shadow_settlements", "shadow_predictions"):
        op.drop_table(table)
