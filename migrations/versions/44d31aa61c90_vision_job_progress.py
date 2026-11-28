"""Store the job mode and durable media progress."""

import sqlalchemy as sa
from alembic import op

revision = "44d31aa61c90"
down_revision = "26af12a79bc8"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "jobs", sa.Column("mode", sa.String(16), nullable=False, server_default="inventory")
    )
    op.add_column(
        "jobs", sa.Column("processed_media", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("jobs", sa.Column("total_media", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("jobs", "total_media")
    op.drop_column("jobs", "processed_media")
    op.drop_column("jobs", "mode")
