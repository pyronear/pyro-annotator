"""Add crop_bucket_key to detections and platform_detections_count to sequences

Revision ID: a9b0c1d2e3f4
Revises: f8a9b0c1d2e3
Create Date: 2026-12-15 10:00:00.000000

"""

import sqlalchemy as sa
from alembic import op

revision = "a9b0c1d2e3f4"
down_revision = "f8a9b0c1d2e3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both nullable with no backfill: re-running the alert import over a past
    # range fills them for sequences that already exist.
    op.add_column(
        "detections", sa.Column("crop_bucket_key", sa.String(), nullable=True)
    )
    op.add_column(
        "sequences",
        sa.Column("platform_detections_count", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("sequences", "platform_detections_count")
    op.drop_column("detections", "crop_bucket_key")
