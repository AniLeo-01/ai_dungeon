"""Initial schema

Revision ID: 001
Revises:
Create Date: 2024-01-01 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enums
    build_status = postgresql.ENUM('pending','running','completed','failed', name='build_status')
    asset_type   = postgresql.ENUM('game_logic','react_ui','world_data',    name='asset_type')
    log_level    = postgresql.ENUM('info','success','agent','error','warning', name='log_level')
    build_status.create(op.get_bind(), checkfirst=True)
    asset_type.create(op.get_bind(),   checkfirst=True)
    log_level.create(op.get_bind(),    checkfirst=True)

    op.create_table('game_sessions',
        sa.Column('id',         sa.String(),          nullable=False),
        sa.Column('status',     sa.Enum('pending','running','completed','failed', name='build_status'), nullable=False),
        sa.Column('config',     postgresql.JSONB(),   nullable=False),
        sa.Column('game_data',  postgresql.JSONB(),   nullable=True),
        sa.Column('error_msg',  sa.Text(),            nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_game_sessions_status', 'game_sessions', ['status'])

    op.create_table('build_logs',
        sa.Column('id',         sa.Integer(),         nullable=False, autoincrement=True),
        sa.Column('session_id', sa.String(),          nullable=False),
        sa.Column('step',       sa.String(100),       nullable=False),
        sa.Column('message',    sa.Text(),            nullable=False),
        sa.Column('level',      sa.Enum('info','success','agent','error','warning', name='log_level'), nullable=False),
        sa.Column('progress',   sa.Float(),           nullable=False, server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_build_logs_session_id', 'build_logs', ['session_id'])

    op.create_table('generated_assets',
        sa.Column('id',            sa.Integer(),  nullable=False, autoincrement=True),
        sa.Column('session_id',    sa.String(),   nullable=False),
        sa.Column('asset_type',    sa.Enum('game_logic','react_ui','world_data', name='asset_type'), nullable=False),
        sa.Column('content',       sa.Text(),     nullable=False),
        sa.Column('verified',      sa.Boolean(),  nullable=False, server_default='false'),
        sa.Column('verify_errors', sa.Text(),     nullable=True),
        sa.Column('created_at',    sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_generated_assets_session_id', 'generated_assets', ['session_id'])

    op.create_table('live_game_states',
        sa.Column('id',         sa.Integer(),         nullable=False, autoincrement=True),
        sa.Column('session_id', sa.String(),          nullable=False),
        sa.Column('hero_stats', postgresql.JSONB(),   nullable=False),
        sa.Column('enemies',    postgresql.JSONB(),   nullable=False),
        sa.Column('npcs',       postgresql.JSONB(),   nullable=False),
        sa.Column('chests',     postgresql.JSONB(),   nullable=False),
        sa.Column('player_pos', postgresql.JSONB(),   nullable=False),
        sa.Column('map_grid',   postgresql.JSONB(),   nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['session_id'], ['game_sessions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id'),
    )


def downgrade() -> None:
    op.drop_table('live_game_states')
    op.drop_table('generated_assets')
    op.drop_table('build_logs')
    op.drop_table('game_sessions')
    op.execute("DROP TYPE IF EXISTS build_status")
    op.execute("DROP TYPE IF EXISTS asset_type")
    op.execute("DROP TYPE IF EXISTS log_level")
