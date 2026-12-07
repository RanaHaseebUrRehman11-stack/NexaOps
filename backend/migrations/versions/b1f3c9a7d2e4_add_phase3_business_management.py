"""add phase 3 business management tables and business profile fields

Revision ID: b1f3c9a7d2e4
Revises: 9549f5ae7441
Create Date: 2026-12-07 12:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b1f3c9a7d2e4'
down_revision: Union[str, Sequence[str], None] = '9549f5ae7441'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Extend businesses and create operating-hours/catalog tables."""

    # --- Business profile fields -------------------------------------------------
    op.add_column('businesses', sa.Column('slug', sa.String(length=160), nullable=True))
    op.add_column('businesses', sa.Column('description', sa.Text(), nullable=True))
    op.add_column('businesses', sa.Column('category', sa.String(length=80), nullable=True))
    op.add_column('businesses', sa.Column('email', sa.String(length=255), nullable=True))
    op.add_column('businesses', sa.Column('phone', sa.String(length=30), nullable=True))
    op.add_column('businesses', sa.Column('website', sa.String(length=255), nullable=True))
    op.add_column('businesses', sa.Column('address', sa.String(length=255), nullable=True))
    op.add_column('businesses', sa.Column('city', sa.String(length=100), nullable=True))
    op.add_column('businesses', sa.Column('country', sa.String(length=100), nullable=True))
    op.add_column('businesses', sa.Column('logo_url', sa.String(length=500), nullable=True))
    op.add_column(
        'businesses',
        sa.Column(
            'timezone',
            sa.String(length=64),
            server_default=sa.text("'UTC'"),
            nullable=False,
        ),
    )
    op.add_column(
        'businesses',
        sa.Column(
            'is_active',
            sa.Boolean(),
            server_default=sa.text('true'),
            nullable=False,
        ),
    )

    # Backfill deterministic, unique slugs for any pre-existing business rows.
    op.execute("UPDATE businesses SET slug = 'business-' || id WHERE slug IS NULL OR slug = ''")
    op.alter_column('businesses', 'slug', existing_type=sa.String(length=160), nullable=False)
    op.create_unique_constraint('uq_businesses_slug', 'businesses', ['slug'])
    op.create_index('ix_businesses_is_active', 'businesses', ['is_active'], unique=False)

    # --- Operating hours ---------------------------------------------------------
    op.create_table(
        'business_operating_hours',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('day_of_week', sa.Integer(), nullable=False),
        sa.Column('open_time', sa.Time(), nullable=True),
        sa.Column('close_time', sa.Time(), nullable=True),
        sa.Column('is_closed', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('business_id', 'day_of_week', name='uq_business_operating_hours_business_day'),
        sa.CheckConstraint('day_of_week >= 0 AND day_of_week <= 6', name='ck_business_operating_hours_day_of_week'),
        sa.CheckConstraint(
            'is_closed OR (open_time IS NOT NULL AND close_time IS NOT NULL AND open_time < close_time)',
            name='ck_business_operating_hours_time_range',
        ),
    )

    # --- Service categories ------------------------------------------------------
    op.create_table(
        'service_categories',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('business_id', 'name', name='uq_service_categories_business_name'),
    )
    op.create_index(
        'ix_service_categories_business_id_active',
        'service_categories',
        ['business_id', 'is_active'],
        unique=False,
    )

    # --- Services ----------------------------------------------------------------
    op.create_table(
        'services',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('business_id', sa.Integer(), nullable=False),
        sa.Column('category_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=150), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('duration_minutes', sa.Integer(), nullable=False),
        sa.Column('price', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default=sa.text("'USD'"), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['business_id'], ['businesses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['category_id'], ['service_categories.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('business_id', 'name', name='uq_services_business_name'),
        sa.CheckConstraint(
            'duration_minutes > 0 AND duration_minutes <= 1440',
            name='ck_services_duration_minutes',
        ),
        sa.CheckConstraint('price >= 0', name='ck_services_price_non_negative'),
    )
    op.create_index('ix_services_business_id_active', 'services', ['business_id', 'is_active'], unique=False)
    op.create_index('ix_services_category_id', 'services', ['category_id'], unique=False)


def downgrade() -> None:
    """Remove Phase 3 tables and business profile columns."""

    op.drop_index('ix_services_category_id', table_name='services')
    op.drop_index('ix_services_business_id_active', table_name='services')
    op.drop_table('services')

    op.drop_index('ix_service_categories_business_id_active', table_name='service_categories')
    op.drop_table('service_categories')

    op.drop_table('business_operating_hours')

    op.drop_index('ix_businesses_is_active', table_name='businesses')
    op.drop_constraint('uq_businesses_slug', 'businesses', type_='unique')

    for column in (
        'is_active',
        'timezone',
        'logo_url',
        'country',
        'city',
        'address',
        'website',
        'phone',
        'email',
        'category',
        'description',
        'slug',
    ):
        op.drop_column('businesses', column)
