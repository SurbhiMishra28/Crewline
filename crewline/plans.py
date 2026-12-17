"""Subscription plans and their limits. Plan changes are manual at launch (see crewline/admin.py)."""

PLANS = {
    "free": {
        "key": "free", "name": "Free", "price_usd": 0,
        "max_active_projects": 1, "default_token_cap": 50000, "max_token_cap": 75000,
        "daily_emails": 5,
        "summary": "1 active project, 50,000 tokens per project, 5 emails a day.",
    },
    "starter": {
        "key": "starter", "name": "Starter", "price_usd": 29,
        "max_active_projects": 5, "default_token_cap": 150000, "max_token_cap": 250000,
        "daily_emails": 20,
        "summary": "5 active projects, 150,000 tokens per project, 20 emails a day.",
    },
    "pro": {
        "key": "pro", "name": "Pro", "price_usd": 99,
        "max_active_projects": 25, "default_token_cap": 500000, "max_token_cap": 1000000,
        "daily_emails": 100,
        "summary": "25 active projects, 500,000 tokens per project, 100 emails a day.",
    },
}
DEFAULT_PLAN = "free"
PLAN_ORDER = ("free", "starter", "pro")


def limits(plan):
    return PLANS.get((plan or "").lower(), PLANS[DEFAULT_PLAN])


def public():
    return [PLANS[k] for k in PLAN_ORDER]
