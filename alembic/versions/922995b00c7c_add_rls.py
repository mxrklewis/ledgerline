"""
add_rls

Revision ID: 922995b00c7c
Revises: 2f6c13c147ff

Enforce RLS on all tables that have a platform_id column.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from sqlalchemy import text
from app.database.rls import RLS_upgrade, RLS_downgrade, TO_CHANGE


# revision identifiers, used by Alembic.
revision: str = '922995b00c7c'
down_revision: Union[str, None] = '2f6c13c147ff'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



def upgrade() -> None:
    """Upgrade schema."""
    # commands 
    for change in TO_CHANGE:
        op.execute(
            text(RLS_upgrade(change['table'], change['policy_name']))
        )



def downgrade() -> None:
    """Downgrade schema."""
    # commands 
    for change in TO_CHANGE:
        op.execute(
            text(RLS_downgrade(change['table'], change['policy_name']))
        )