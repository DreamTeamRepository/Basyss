"""ciudad de la organización y categorías de ranking (#226, ADR 0014)

Suma la ciudad y la provincia de la organización (códigos y nombres de Georef, nulas
para las que ya existen) y el catálogo de categorías de ranking de la plataforma, con su
asociación opcional desde cada categoría. Carga el catálogo inicial: Libre y Maxi +30 a
+60 masculino; Libre y Maxi +30 a +40 femenino.

Revision ID: f8293d9d847f
Revises: 15fc43083129
Create Date: 2026-12-09 13:21:59.880158

"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = 'f8293d9d847f'
down_revision = '15fc43083129'
branch_labels = None
depends_on = None

# Ids fijos: son los mismos en todas las bases.
NAMESPACE = uuid.UUID('6f1d1c8e-4a0b-4d5e-9b37-1f0e2c3a4b5d')
CATALOG = [
    ('male', 'Libre', None),
    *(('male', f'Maxi +{age}', age) for age in (30, 35, 40, 45, 50, 55, 60)),
    ('female', 'Libre', None),
    *(('female', f'Maxi +{age}', age) for age in (30, 35, 40)),
]


def upgrade():
    ranking_category = op.create_table('ranking_category',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('name', sqlmodel.sql.sqltypes.AutoString(length=100), nullable=False),
    sa.Column('gender', sa.String(length=20), nullable=False),
    sa.Column('min_age', sa.Integer(), nullable=True),
    sa.Column('created_at', sqlmodel.sql.sqltypes.UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('gender', 'name', name='uq_ranking_category_name')
    )
    now = datetime.now(timezone.utc)
    op.bulk_insert(
        ranking_category,
        [
            {
                'id': uuid.uuid5(NAMESPACE, f'{gender}:{name}'),
                'name': name,
                'gender': gender,
                'min_age': min_age,
                'created_at': now,
            }
            for gender, name, min_age in CATALOG
        ],
    )
    op.add_column('category', sa.Column('ranking_category_id', sa.Uuid(), nullable=True))
    op.create_index(op.f('ix_category_ranking_category_id'), 'category', ['ranking_category_id'], unique=False)
    op.create_foreign_key('category_ranking_category_id_fkey', 'category', 'ranking_category', ['ranking_category_id'], ['id'], ondelete='SET NULL')
    op.add_column('organization', sa.Column('city_code', sqlmodel.sql.sqltypes.AutoString(length=20), nullable=True))
    op.add_column('organization', sa.Column('city_name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True))
    op.add_column('organization', sa.Column('province_code', sqlmodel.sql.sqltypes.AutoString(length=10), nullable=True))
    op.add_column('organization', sa.Column('province_name', sqlmodel.sql.sqltypes.AutoString(length=100), nullable=True))


def downgrade():
    op.drop_column('organization', 'province_name')
    op.drop_column('organization', 'province_code')
    op.drop_column('organization', 'city_name')
    op.drop_column('organization', 'city_code')
    op.drop_constraint('category_ranking_category_id_fkey', 'category', type_='foreignkey')
    op.drop_index(op.f('ix_category_ranking_category_id'), table_name='category')
    op.drop_column('category', 'ranking_category_id')
    op.drop_table('ranking_category')
