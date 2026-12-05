"""Command line tools:

    python -m app.cli migrate
    python -m app.cli create-school --name "Victory University" --admin-name "Ada" --admin-email ada@victory.edu --type university
    python -m app.cli create-admin --email ada@victory.edu --school victory-university --name "Ada"
    python -m app.cli reset-password --email someone@school.edu
    python -m app.cli seed-demo [--reset] [--no-basics]
    python -m app.cli check
"""

import argparse
import sys

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("migrate", help="Create or update the database tables")
    sub.add_parser("check", help="Show the settings in use and test the database")
    sub.add_parser("worker", help="Run the background job worker (instead of inside the web process)")
    sub.add_parser("housekeeping", help="Run the cleanup tasks once now")

    school = sub.add_parser("create-school", help="Create a school and its first administrator")
    school.add_argument("--name", required=True)
    school.add_argument("--admin-name", required=True)
    school.add_argument("--admin-email", required=True)
    school.add_argument("--admin-password", help="Leave out to be asked for it (hidden)")
    school.add_argument("--licence", type=int, default=2500, help="Student licence limit")
    school.add_argument("--type", choices=["secondary", "university"], default="secondary", help="Kind of institution")

    reset = sub.add_parser("reset-password", help="Give someone a new temporary password (they must change it)")
    reset.add_argument("--email", required=True)

    seed = sub.add_parser("seed-demo", help="Load demo schools, users, lessons and submissions")
    seed.add_argument("--reset", action="store_true", help="Delete ALL existing data first")
    seed.add_argument("--no-basics", action="store_true", help="Skip building Basics for the demo notes")

    args = parser.parse_args(argv)
    settings = get_settings()

    try:
        db = get_db()          # opens the database and applies any pending migrations

        if args.cmd == "migrate":
            print("Database is up to date:", settings.database_url)

        elif args.cmd == "check":
            print("Database      :", settings.database_url, f"({db.kind})")
            print("Schools       :", db.scalar("SELECT COUNT(*) FROM organizations"))
            print("Users         :", db.scalar("SELECT COUNT(*) FROM users"))
            print("Environment   :", settings.env)
            print("Dev mode      :", settings.dev_mode)
            print("Storage       :", settings.storage)
            for problem in settings.production_problems():
                print("UNSAFE        :", problem)
            print("Email codes   :", "on" if settings.email_code_required else "off")

        elif args.cmd == "worker":
            from app.worker import run_forever

            run_forever()

        elif args.cmd == "housekeeping":
            from app.services import maintenance

            print(maintenance.run(db, force=True))

        elif args.cmd == "create-school":
            from app.services.orgs import create_school

            password = args.admin_password
            if not password:
                import getpass
                password = getpass.getpass("Password for the new admin (input hidden): ")
                if getpass.getpass("Type it again: ") != password:
                    print("The passwords do not match.")
                    return 1
            result = create_school(
                db, name=args.name, admin_name=args.admin_name, admin_email=args.admin_email,
                admin_password=password, licence_limit=args.licence, institution=args.type)
            print(f"School created: {args.name}  (slug: {result['slug']})")
            print(f"Admin email   : {result['admin_email']}")

        elif args.cmd == "reset-password":
            from app.core import security
            from app.core.db import clean_email

            email = clean_email(args.email)
            if not db.one("SELECT id FROM users WHERE email = ?", (email,)):
                print("No account with that email.")
                return 1
            temp = security.temp_password()
            db.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 1, failed_logins = 0, "
                "locked_until = NULL WHERE email = ?", (security.hash_password(temp), email))
            db.execute("DELETE FROM sessions WHERE user_id = (SELECT id FROM users WHERE email = ?)", (email,))
            db.execute("DELETE FROM trusted_devices WHERE user_id = (SELECT id FROM users WHERE email = ?)", (email,))
            print(f"New temporary password for {email}: {temp}")

        elif args.cmd == "seed-demo":
            from app.seed import seed_demo, wipe

            if settings.production:
                print("Refusing: demo accounts share a public password. Never load them on a live server.")
                return 1
            if db.scalar("SELECT COUNT(*) FROM users") and not args.reset:
                print("The database already has data. Use --reset to delete it and load the demo.")
                return 1
            if args.reset:
                wipe(db)
            result = seed_demo(db, with_basics=not args.no_basics)
            print("Demo data loaded. Every account uses the password:", result["password"])
            for role, email, where in result["accounts"]:
                print(f"  {role:<14} {email:<34} {where}")

    except AppError as exc:
        print("Error:", exc.detail)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
