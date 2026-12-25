"""Seed only an empty catalog. Validate an existing catalog; never rewrite it silently."""
from sqlalchemy import func, select
from app.core.database import SessionLocal
from app.models import Dish, Restaurant
from scripts.seed import seed_database
from scripts.verify_db import verify_database


def main():
    with SessionLocal() as db:
        counts = (db.scalar(select(func.count()).select_from(Restaurant)),
                  db.scalar(select(func.count()).select_from(Dish)))
    if counts == (0, 0):
        seed_database()
    elif counts != (120, 3000):
        raise RuntimeError("Unexpected catalog counts. Back up and inspect the deployment database before seeding.")
    verify_database()

if __name__ == "__main__":
    main()
