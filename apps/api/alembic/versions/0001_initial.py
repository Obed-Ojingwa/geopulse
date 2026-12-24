"""Initial schema.

Written as plain SQL so every column, index and constraint is easy to read.
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = ["profiles", "aois", "scenes", "observations", "jobs", "alerts", "api_keys"]


def upgrade() -> None:
    # On Supabase PostGIS belongs in `extensions`. If it is already installed anywhere this is a no-op.
    op.execute("CREATE SCHEMA IF NOT EXISTS extensions")
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis WITH SCHEMA extensions")

    op.execute("""
        CREATE TABLE profiles (
            user_id uuid PRIMARY KEY,
            role text NOT NULL DEFAULT 'user' CONSTRAINT profiles_role_check CHECK (role IN ('user','admin')),
            created_at timestamptz NOT NULL DEFAULT now()
        )""")
    # auth.users only exists on Supabase, not in the local or CI database.
    op.execute("""
        DO $$ BEGIN
            IF to_regclass('auth.users') IS NOT NULL THEN
                ALTER TABLE profiles ADD CONSTRAINT profiles_user_fk
                    FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE CASCADE;
            END IF;
        END $$""")

    op.execute("""
        CREATE TABLE aois (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
            name text NOT NULL,
            geom geometry(Polygon, 4326) NOT NULL,
            area_km2 double precision NOT NULL,
            date_from date NOT NULL,
            date_to date NOT NULL
        )""")
    op.execute("CREATE INDEX idx_aois_geom ON aois USING gist (geom)")
    op.execute("CREATE INDEX ix_aois_owner_id ON aois (owner_id)")

    op.execute("""
        CREATE TABLE scenes (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            stac_id text NOT NULL UNIQUE,
            acquired_at date NOT NULL,
            cloud_cover double precision NOT NULL,
            mgrs_tile text NOT NULL
        )""")

    op.execute("""
        CREATE TABLE observations (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            aoi_id uuid NOT NULL REFERENCES aois(id) ON DELETE CASCADE,
            scene_id uuid NOT NULL REFERENCES scenes(id) ON DELETE CASCADE,
            acquired_at date NOT NULL,
            ndvi_mean double precision,
            ndwi_mean double precision,
            ndbi_mean double precision,
            valid_fraction double precision NOT NULL,
            n_pixels integer NOT NULL,
            CONSTRAINT observations_aoi_scene_key UNIQUE (aoi_id, scene_id)
        )""")
    op.execute("CREATE INDEX idx_observations_aoi_date ON observations (aoi_id, acquired_at)")

    op.execute("""
        CREATE TABLE jobs (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            aoi_id uuid NOT NULL REFERENCES aois(id) ON DELETE CASCADE,
            owner_id uuid NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
            status text NOT NULL DEFAULT 'queued'
                CONSTRAINT jobs_status_check CHECK (status IN ('queued','running','done','failed')),
            progress integer NOT NULL DEFAULT 0,
            message text NOT NULL DEFAULT 'Waiting to start',
            error text,
            attempts integer NOT NULL DEFAULT 0,
            heartbeat_at timestamptz,
            started_at timestamptz,
            finished_at timestamptz
        )""")
    op.execute("CREATE INDEX idx_jobs_status_created ON jobs (status, created_at)")
    op.execute("CREATE INDEX ix_jobs_aoi_id ON jobs (aoi_id)")
    op.execute("CREATE INDEX ix_jobs_owner_id ON jobs (owner_id)")

    op.execute("""
        CREATE TABLE alerts (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            aoi_id uuid NOT NULL REFERENCES aois(id) ON DELETE CASCADE,
            observation_id uuid NOT NULL REFERENCES observations(id) ON DELETE CASCADE,
            index_name text NOT NULL,
            z_score double precision NOT NULL,
            direction text NOT NULL,
            acquired_at date NOT NULL
        )""")
    op.execute("CREATE INDEX ix_alerts_aoi_id ON alerts (aoi_id)")

    op.execute("""
        CREATE TABLE api_keys (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            created_at timestamptz NOT NULL DEFAULT now(),
            owner_id uuid NOT NULL REFERENCES profiles(user_id) ON DELETE CASCADE,
            name text NOT NULL,
            key_hash text NOT NULL UNIQUE,
            prefix text NOT NULL,
            revoked_at timestamptz,
            last_used_at timestamptz
        )""")
    op.execute("CREATE INDEX ix_api_keys_owner_id ON api_keys (owner_id)")

    # RLS on with no policies: Supabase's auto-generated REST API can read nothing.
    # The backend connects as the table owner, which bypasses RLS, and checks ownership in code.
    for table in [*TABLES, "alembic_version"]:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
