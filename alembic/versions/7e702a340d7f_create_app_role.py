"""
create_app_role

Revision ID: 7e702a340d7f
Revises: 922995b00c7c

Provisions an app user role to connect to the db
"""

import os
from typing import Sequence, Union
from dotenv import load_dotenv

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7e702a340d7f'
down_revision: Union[str, None] = '922995b00c7c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None



load_dotenv()

ROLE_NAME = os.environ.get('APP_DB_ROLE_USER')
password = os.environ.get('APP_DB_ROLE_PASSWORD')

 
def upgrade():
    # create the role only if it doesn't already exist 
    op.execute(
        f"""
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE_NAME}') THEN
                CREATE ROLE {ROLE_NAME} WITH LOGIN PASSWORD '{password}';
            END IF;
        END
        $$;
        """
    )
 
    # give the role permission to use all existing tables
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {ROLE_NAME};")
 
    # ensure all future tables give the same permissions to the role
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE_NAME};"
    )
 
    # Also grant usage on sequences 
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {ROLE_NAME};")
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT USAGE, SELECT ON SEQUENCES TO {ROLE_NAME};"
    )


 
 
def downgrade():
    # revoke permissions then drop the role

    op.execute(f"REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {ROLE_NAME};")

    op.execute(f"REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {ROLE_NAME};")

    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM {ROLE_NAME};"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"REVOKE USAGE, SELECT ON SEQUENCES FROM {ROLE_NAME};"
    )
    op.execute(
        f"""
        DO $$
        BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = '{ROLE_NAME}') THEN
                DROP ROLE {ROLE_NAME};
            END IF;
        END
        $$;
        """
    )
