"""Owner watchlists and immutable recorded portfolio valuations."""

import sqlalchemy as sa
from alembic import op

revision = "0004_watchlists_valuations"
down_revision = "0003_risk_limits"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watchlists",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_id", sa.String(100), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("symbols", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_watchlists_owner_id", "watchlists", ["owner_id"])
    op.create_table(
        "valuation_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("portfolio_id", sa.String(36), sa.ForeignKey("portfolios.id"), nullable=False),
        sa.Column("valued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mark_session", sa.Date(), nullable=True),
        sa.Column("bars_snapshot", sa.String(32), nullable=True),
        sa.Column("ledger_sha256", sa.String(64), nullable=False),
        sa.Column("valuation", sa.JSON(), nullable=False),
        sa.Column("benchmark_adjusted_close", sa.Numeric(24, 8), nullable=True),
    )
    op.create_index(
        "ix_valuations_order", "valuation_snapshots", ["portfolio_id", "valued_at", "id"]
    )
    op.execute("""CREATE TRIGGER immutable_valuation BEFORE UPDATE OR DELETE ON valuation_snapshots
        FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation()""")


def downgrade() -> None:
    op.drop_table("valuation_snapshots")
    op.drop_table("watchlists")
