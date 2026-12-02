"""invitación a delegado de un equipo

Revision ID: c3f1a7d2e913
Revises: 50a6e57e4ebd
Create Date: 2026-12-02 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'c3f1a7d2e913'
down_revision = '50a6e57e4ebd'
branch_labels = None
depends_on = None


def upgrade():
    # La invitación a ser delegado de un equipo (E3.13). Borrar el equipo la borra.
    op.add_column('invitation', sa.Column('team_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_invitation_team_id'), 'invitation', ['team_id'], unique=False)
    op.create_foreign_key(
        'invitation_team_id_fkey', 'invitation', 'team', ['team_id'], ['id'], ondelete='CASCADE'
    )


def downgrade():
    op.drop_constraint('invitation_team_id_fkey', 'invitation', type_='foreignkey')
    op.drop_index(op.f('ix_invitation_team_id'), table_name='invitation')
    op.drop_column('invitation', 'team_id')
