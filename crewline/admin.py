"""Small admin CLI for manual plan changes at launch.
Usage:
  python -m crewline.admin list-users
  python -m crewline.admin set-plan <email> <free|starter|pro>"""
import sys

from . import db, plans


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    db.init()
    if not argv:
        print(__doc__)
        return 1
    if argv[0] == "list-users":
        rows = db.rows("SELECT u.id,u.email,u.name,t.name AS workspace,t.plan FROM users u JOIN tenants t ON t.id=u.tenant_id ORDER BY u.id")
        for r in rows:
            print(f"{r['id']}\t{r['email']}\t{r['workspace']}\t{r['plan']}")
        return 0
    if argv[0] == "set-plan" and len(argv) == 3:
        email, plan = argv[1].strip().lower(), argv[2].strip().lower()
        if plan not in plans.PLANS:
            print("Plan must be one of: " + ", ".join(plans.PLANS))
            return 1
        u = db.row("SELECT * FROM users WHERE email=?", (email,))
        if not u:
            print("No user with that email.")
            return 1
        db.run("UPDATE tenants SET plan=? WHERE id=?", (plan, u["tenant_id"]))
        print(f"{email}: workspace plan is now {plan}.")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
