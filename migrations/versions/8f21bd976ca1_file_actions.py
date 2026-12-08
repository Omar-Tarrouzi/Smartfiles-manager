"""Private file action plans and recovery journal."""

import sqlalchemy as sa
from alembic import op

revision = "8f21bd976ca1"
down_revision = "44d31aa61c90"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "file_actions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("library_id", sa.Integer, sa.ForeignKey("libraries.id"), nullable=False),
        sa.Column("scan_id", sa.Integer, sa.ForeignKey("scans.id"), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("destination", sa.String(80)),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("items", sa.JSON, nullable=False),
        sa.Column("created_at", sa.Integer, nullable=False),
    )
    op.create_index("ix_file_actions_library_id", "file_actions", ["library_id"])


def downgrade():
    op.drop_index("ix_file_actions_library_id", table_name="file_actions")
    op.drop_table("file_actions")
