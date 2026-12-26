"""two-way sync, and emails put off until later"""

import sqlalchemy as sa
from alembic import op

import quill.db.base

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("sorted_emails", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("answered", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("later_at", quill.db.base.UTCDateTime(timezone=True), nullable=True)
        )
    # Until now, what people did in Gmail itself was missed. Looking at every inbox afresh once
    # catches up with it. Emails that are already sorted stay as they are.
    op.execute("UPDATE mail_connections SET cursor = NULL WHERE refresh_token IS NOT NULL")


def downgrade() -> None:
    with op.batch_alter_table("sorted_emails", schema=None) as batch_op:
        batch_op.drop_column("later_at")
        batch_op.drop_column("answered")
