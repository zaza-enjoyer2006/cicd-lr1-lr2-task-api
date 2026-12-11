"""Create the tasks table."""

import sqlalchemy as sa
from alembic import op


revision = "0001_create_tasks"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "tasks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("done", sa.Boolean(), nullable=False),
        sqlite_autoincrement=True,
    )


def downgrade():
    op.drop_table("tasks")
