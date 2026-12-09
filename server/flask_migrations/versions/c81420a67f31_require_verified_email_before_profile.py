"""Create application profiles only after Supabase email confirmation."""
from alembic import op

revision = "c81420a67f31"
down_revision = "b43a8f23d119"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
    CREATE OR REPLACE FUNCTION public.create_lrnm_auth_profile()
    RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=public AS $$
    DECLARE handle text;
    BEGIN
      IF NEW.email_confirmed_at IS NULL THEN
        RETURN NEW;
      END IF;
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
      SELECT t.tgfoid INTO attached FROM pg_trigger t
      JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='auth' AND c.relname='users'
        AND t.tgname='lrnm_auth_profile_verified' AND NOT t.tgisinternal;
      IF attached IS NOT NULL AND attached IS DISTINCT FROM expected THEN
        RAISE EXCEPTION 'Refusing to replace unexpected auth.users trigger lrnm_auth_profile_verified';
      END IF;
    END $$
    """)
    op.execute("DROP TRIGGER IF EXISTS lrnm_auth_profile_verified ON auth.users")
    op.execute("""
    CREATE TRIGGER lrnm_auth_profile_verified
    AFTER UPDATE OF email_confirmed_at ON auth.users
    FOR EACH ROW WHEN (OLD.email_confirmed_at IS NULL AND NEW.email_confirmed_at IS NOT NULL)
    EXECUTE FUNCTION public.create_lrnm_auth_profile()
    """)


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP TRIGGER IF EXISTS lrnm_auth_profile_verified ON auth.users")
    # Revert the trigger function behavior but retain the original signup trigger.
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
