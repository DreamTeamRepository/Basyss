"""sponsor del torneo

Revision ID: bfaf0d6302b3
Revises: 4aadf2150d2b
Create Date: 2026-12-06 16:03:58.767799

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'bfaf0d6302b3'
down_revision = '4aadf2150d2b'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('tournament', sa.Column('sponsor_name', sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True))
    op.add_column('tournament', sa.Column('sponsor_logo_key', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True))
    # El plan gratis tiene todas las funciones (app/core/db.py): suma la nueva. En una
    # base nueva, init_db ya lo crea con ella.
    op.execute(
        """
        UPDATE plan SET features = (features::jsonb || '["sponsor"]'::jsonb)::json
        WHERE code = 'gratis' AND NOT features::jsonb @> '["sponsor"]'::jsonb
        """
    )


def downgrade():
    op.execute("UPDATE plan SET features = (features::jsonb - 'sponsor')::json")
    op.drop_column('tournament', 'sponsor_logo_key')
    op.drop_column('tournament', 'sponsor_name')
