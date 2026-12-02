"""cuerpo técnico en el plantel

Revision ID: ee80b3b53531
Revises: c3f1a7d2e913
Create Date: 2026-12-02 15:00:00.000000

- Cada entrada del plantel tiene su rol (E3.16): `player` (las que ya estaban),
  `head_coach` (DT) o `assistant_coach` (asistente).
- Una persona activa una vez como jugador y una vez en el cuerpo técnico de cada plantel,
  a lo sumo un DT activo por plantel, y solo los jugadores llevan camiseta.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'ee80b3b53531'
down_revision = 'c3f1a7d2e913'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'roster_entry',
        sa.Column('role', sa.String(length=20), server_default='player', nullable=False),
    )
    op.create_check_constraint(
        'ck_roster_entry_role',
        'roster_entry',
        "role IN ('player', 'head_coach', 'assistant_coach')",
    )
    op.create_check_constraint(
        'ck_roster_entry_jersey_player',
        'roster_entry',
        "role = 'player' OR jersey_number IS NULL",
    )
    op.drop_index(
        'uq_roster_entry_active_player',
        table_name='roster_entry',
        postgresql_where=sa.text('left_on IS NULL'),
    )
    op.create_index(
        'uq_roster_entry_active_player',
        'roster_entry',
        ['registration_id', 'org_person_id'],
        unique=True,
        postgresql_where=sa.text("left_on IS NULL AND role = 'player'"),
    )
    op.create_index(
        'uq_roster_entry_active_staff',
        'roster_entry',
        ['registration_id', 'org_person_id'],
        unique=True,
        postgresql_where=sa.text(
            "left_on IS NULL AND role IN ('head_coach', 'assistant_coach')"
        ),
    )
    op.create_index(
        'uq_roster_entry_active_head_coach',
        'roster_entry',
        ['registration_id'],
        unique=True,
        postgresql_where=sa.text("left_on IS NULL AND role = 'head_coach'"),
    )


def downgrade():
    # El cuerpo técnico no entra en el plantel de antes (solo jugadores): se borra.
    op.execute("DELETE FROM roster_entry WHERE role <> 'player'")
    op.drop_index(
        'uq_roster_entry_active_head_coach',
        table_name='roster_entry',
        postgresql_where=sa.text("left_on IS NULL AND role = 'head_coach'"),
    )
    op.drop_index(
        'uq_roster_entry_active_staff',
        table_name='roster_entry',
        postgresql_where=sa.text(
            "left_on IS NULL AND role IN ('head_coach', 'assistant_coach')"
        ),
    )
    op.drop_index(
        'uq_roster_entry_active_player',
        table_name='roster_entry',
        postgresql_where=sa.text("left_on IS NULL AND role = 'player'"),
    )
    op.create_index(
        'uq_roster_entry_active_player',
        'roster_entry',
        ['registration_id', 'org_person_id'],
        unique=True,
        postgresql_where=sa.text('left_on IS NULL'),
    )
    op.drop_constraint('ck_roster_entry_jersey_player', 'roster_entry', type_='check')
    op.drop_constraint('ck_roster_entry_role', 'roster_entry', type_='check')
    op.drop_column('roster_entry', 'role')
