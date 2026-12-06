"""Owner-specific portfolio risk alert thresholds."""

import sqlalchemy as sa
from alembic import op

revision = "0003_risk_limits"
down_revision = "0002_append_only"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "portfolios",
        sa.Column("risk_limits", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
    )
    op.alter_column("portfolios", "risk_limits", server_default=None)


def downgrade() -> None:
    op.drop_column("portfolios", "risk_limits")
