"""Enforce unique public usernames and create profiles from Supabase Auth."""
from alembic import op
import sqlalchemy as sa

revision = "f72bc84e1a09"
down_revision = "e893a2c7510c"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("uq_profiles_username_lower", "profiles", [sa.text("lower(username)")], unique=True)
    if op.get_bind().dialect.name == "postgresql":
        op.execute("""
        CREATE OR REPLACE FUNCTION public.create_lrnm_auth_profile()
        RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
        DECLARE handle text;
        BEGIN
          handle := NULLIF(trim(left(COALESCE(NEW.raw_user_meta_data->>'username',''),32)), '');
          IF handle !~ '^[A-Za-z0-9_.-]{3,32}$' THEN handle := NULL; END IF;
          INSERT INTO public.profiles(id,email,username,role,is_active,created_at,updated_at)
          VALUES(NEW.id::text,NEW.email,handle,'student',true,now(),now())
          ON CONFLICT (id) DO UPDATE SET email=EXCLUDED.email,
            username=COALESCE(public.profiles.username,EXCLUDED.username),updated_at=now();
          RETURN NEW;
        END; $$
        """)
        op.execute("""
        DO $$ DECLARE attached oid;
        DECLARE expected oid := to_regprocedure('public.create_lrnm_auth_profile()');
        BEGIN
          SELECT t.tgfoid INTO attached
          FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid
          JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname='auth' AND c.relname='users'
            AND t.tgname='lrnm_auth_profile_created' AND NOT t.tgisinternal;
          IF attached IS NOT NULL AND attached IS DISTINCT FROM expected THEN
            RAISE EXCEPTION 'Refusing to replace unexpected auth.users trigger lrnm_auth_profile_created';
          END IF;
        END $$
        """)
        op.execute("DROP TRIGGER IF EXISTS lrnm_auth_profile_created ON auth.users")
        op.execute("CREATE TRIGGER lrnm_auth_profile_created AFTER INSERT ON auth.users FOR EACH ROW EXECUTE FUNCTION public.create_lrnm_auth_profile()")


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS lrnm_auth_profile_created ON auth.users")
        op.execute("DROP FUNCTION IF EXISTS public.create_lrnm_auth_profile()")
    op.drop_index("uq_profiles_username_lower", table_name="profiles")
