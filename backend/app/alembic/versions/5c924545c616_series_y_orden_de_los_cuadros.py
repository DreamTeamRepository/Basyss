"""series a 1, 3, 5 o 7 y orden de los cuadros

Revision ID: 5c924545c616
Revises: 50a6e57e4ebd
Create Date: 2026-12-02 10:18:40.741268

- Los cruces se juegan a 1 partido o al mejor de 3, 5 o 7: un cuadro (o un cruce ya
  armado) a más de 7 queda al mejor de 7, sin los partidos que sobran.
- Los cuadros de una fase tienen su orden (`order`, de 1 en adelante): los que ya
  estaban quedan en el orden en que se crearon.
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '5c924545c616'
down_revision = '50a6e57e4ebd'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("UPDATE stage_group SET best_of = 7 WHERE best_of > 7")
    op.execute("UPDATE matchup SET best_of = 7 WHERE best_of > 7")
    op.execute(
        "DELETE FROM game WHERE matchup_id IS NOT NULL AND game_number > 7"
    )
    op.drop_constraint('ck_group_best_of', 'stage_group', type_='check')
    op.create_check_constraint(
        'ck_group_best_of', 'stage_group', 'best_of IN (1, 3, 5, 7)'
    )
    op.create_check_constraint(
        'ck_matchup_best_of', 'matchup', 'best_of IN (1, 3, 5, 7)'
    )

    op.add_column('stage_group', sa.Column('order', sa.Integer(), nullable=True))
    op.execute(
        """
        UPDATE stage_group AS g SET "order" = numbered.position
        FROM (
            SELECT id, row_number() OVER (
                PARTITION BY stage_id ORDER BY created_at, id
            ) AS position
            FROM stage_group
        ) AS numbered
        WHERE g.id = numbered.id
        """
    )
    op.alter_column('stage_group', 'order', nullable=False)
    op.create_check_constraint('ck_group_order', 'stage_group', '"order" >= 1')
    op.create_unique_constraint(
        'uq_group_order',
        'stage_group',
        ['stage_id', 'order'],
        deferrable=True,
        initially='DEFERRED',
    )


def downgrade():
    op.drop_constraint('uq_group_order', 'stage_group', type_='unique')
    op.drop_constraint('ck_group_order', 'stage_group', type_='check')
    op.drop_column('stage_group', 'order')
    op.drop_constraint('ck_matchup_best_of', 'matchup', type_='check')
    op.drop_constraint('ck_group_best_of', 'stage_group', type_='check')
    op.create_check_constraint(
        'ck_group_best_of', 'stage_group', 'best_of >= 1 AND mod(best_of, 2) = 1'
    )
