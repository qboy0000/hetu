"""Create the first user for a fresh hetu deployment.

Registration is disabled in the web UI, so the initial account must be created
from the command line. This module connects to the same database as the server
(DATABASE_URL env var), applies pending migrations, and creates one user.

Running it again with an existing username is safe: it skips instead of failing.

Run from source tree:
    cd labelu
    python -m labelu.create_first_user -u admin@example.com -p 'your-pass'
    python -m labelu.create_first_user            # interactive prompt

Run inside the Docker container:
    docker compose exec -e DATABASE_URL='mysql://labelu:labelupass@mysql:3306/labeludb' \\
        labelu python -m labelu.create_first_user -u admin@example.com -p 'your-pass'

Environment:
    DATABASE_URL   same as the server. Defaults to the server's SQLite path.
"""

import argparse
import getpass
import sys

from sqlalchemy.orm import Session

from labelu.internal.common.config import settings
from labelu.internal.common.db import SessionLocal, init_tables, begin_transaction
from labelu.internal.common.security import get_password_hash
from labelu.internal.alembic_labelu.run_migrate import run_db_migrations
from labelu.internal.adapter.persistence import crud_user
from labelu.internal.domain.models.user import User


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create the first hetu user (registration is disabled in the UI)."
    )
    parser.add_argument(
        "-u", "--username", help="Login email/username, e.g. admin@example.com"
    )
    parser.add_argument(
        "-p", "--password",
        help="Password (6-18 chars). Prefer interactive input to avoid shell history.",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()

    username = args.username or input("Username (email): ").strip()
    password = args.password
    if password is None:
        password = getpass.getpass("Password (6-18 chars): ")

    if not username:
        print("ERROR: username must not be empty.", file=sys.stderr)
        return 1
    if len(password) < 6 or len(password) > 18:
        print("ERROR: password length must be between 6 and 18 characters.", file=sys.stderr)
        return 1

    print(f"Database: {settings.DATABASE_URL}")
    init_tables()
    run_db_migrations()

    db: Session = SessionLocal()
    try:
        existing = crud_user.get_user_by_username(db, username=username)
        if existing:
            print(f"User '{username}' already exists (id={existing.id}); nothing to do.")
            return 0

        with begin_transaction(db):
            user = crud_user.create(
                db,
                User(username=username, hashed_password=get_password_hash(password)),
            )

        print(f"Created user: id={user.id} username={user.username}")
        print("You can now log in at the web UI with these credentials.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
