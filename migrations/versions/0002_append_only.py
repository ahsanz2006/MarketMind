"""Protect immutable ledger rows against UPDATE/DELETE, including accidental ORM mutations."""

from alembic import op

revision = "0002_append_only"
down_revision = "2563a6ee25d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE FUNCTION reject_ledger_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'ledger is append-only'; END; $$""")
    op.execute("""CREATE TRIGGER immutable_ledger BEFORE UPDATE OR DELETE ON ledger
        FOR EACH ROW EXECUTE FUNCTION reject_ledger_mutation()""")
    op.create_check_constraint(
        "ck_ledger_shape",
        "ledger",
        """
        (kind IN ('BUY','SELL') AND symbol IS NOT NULL AND quantity IS NOT NULL AND price IS NOT NULL AND amount IS NULL)
        OR (kind = 'SPLIT' AND symbol IS NOT NULL AND quantity IS NOT NULL AND price IS NULL AND amount IS NULL AND fee = 0)
        OR (kind = 'DIVIDEND' AND amount IS NOT NULL AND quantity IS NULL AND price IS NULL AND fee <= amount)
        OR (kind IN ('DEPOSIT','WITHDRAW','FEE') AND amount IS NOT NULL AND quantity IS NULL AND price IS NULL AND symbol IS NULL AND fee = 0)
    """,
    )


def downgrade() -> None:
    op.drop_constraint("ck_ledger_shape", "ledger", type_="check")
    op.execute("DROP TRIGGER immutable_ledger ON ledger")
    op.execute("DROP FUNCTION reject_ledger_mutation()")
