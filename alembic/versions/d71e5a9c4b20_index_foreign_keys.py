"""index the foreign keys used to load meetings and their items

Postgres does not index foreign keys by itself, so these lookups read the whole
table.

Revision ID: d71e5a9c4b20
Revises: c3f892a1d047
Create Date: 2027-01-02 10:00:00.000000

"""
from alembic import op

revision = "d71e5a9c4b20"
down_revision = "c3f892a1d047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_meetings_user_id", "meetings", ["user_id"])
    op.create_index("ix_decisions_meeting_id", "decisions", ["meeting_id"])
    op.create_index("ix_action_items_meeting_id", "action_items", ["meeting_id"])
    op.create_index("ix_gaps_meeting_id", "gaps", ["meeting_id"])
    op.create_index("ix_meeting_chunks_meeting_id", "meeting_chunks", ["meeting_id"])


def downgrade() -> None:
    op.drop_index("ix_meeting_chunks_meeting_id", table_name="meeting_chunks")
    op.drop_index("ix_gaps_meeting_id", table_name="gaps")
    op.drop_index("ix_action_items_meeting_id", table_name="action_items")
    op.drop_index("ix_decisions_meeting_id", table_name="decisions")
    op.drop_index("ix_meetings_user_id", table_name="meetings")
