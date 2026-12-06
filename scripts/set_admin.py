"""Grant the first admin role to an existing Supabase-authenticated profile.

Run only from a trusted operator shell after the user has registered.
"""
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT=Path(__file__).resolve().parents[1]
load_dotenv(ROOT/".env")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email",help="Exact registered email address")
    parser.add_argument("--confirm",action="store_true",help="Confirm the privileged role change")
    args=parser.parse_args()
    if not args.confirm:raise SystemExit("Role change not applied. Re-run with --confirm from a trusted server environment.")
    if not os.getenv("DATABASE_URL","").startswith(("postgresql://","postgresql+psycopg://")):
        raise SystemExit("Refusing to change roles unless DATABASE_URL targets PostgreSQL.")
    from server.app import create_app
    from server.app.extensions import db
    from server.app.models import AuditLog,Profile
    app=create_app()
    with app.app_context():
        user=Profile.query.filter(db.func.lower(Profile.email)==args.email.strip().lower()).first()
        if user is None:raise SystemExit("No profile for that email. The user must register and sign in first.")
        if not user.is_active:raise SystemExit("The profile is blocked; activate it through trusted operator workflow first.")
        old_role=user.role;user.role="admin"
        db.session.add(AuditLog(actor_id=user.id,action="bootstrap_admin",target_type="profile",target_id=user.id))
        db.session.commit()
        print(f"Admin role granted to {user.email} (previous role: {old_role}).")


if __name__=="__main__":main()
