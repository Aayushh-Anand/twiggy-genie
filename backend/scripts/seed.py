
import json
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.models import Restaurant, Dish


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = (
    PROJECT_ROOT / "data" / "twiggy_genie_v1"
)


def load_json(filename: str) -> list:
    file_path = DATA_DIR / filename

    if not file_path.exists():
        raise FileNotFoundError(
            f"Dataset file not found: {file_path}"
        )

    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def validate_dataset(restaurants, dishes):
    restaurant_ids = {
        restaurant["id"] for restaurant in restaurants
    }

    dish_ids = {
        dish["id"] for dish in dishes
    }

    if restaurant_ids != {
        f"R{i:03d}" for i in range(1, 121)
    } or len(restaurants) != 120:
        raise ValueError("Invalid restaurant IDs or count")

    if dish_ids != {
        f"D{i:04d}" for i in range(1, 3001)
    } or len(dishes) != 3000:
        raise ValueError("Invalid dish IDs or count")

    for dish in dishes:
        if dish["restaurant_id"] not in restaurant_ids:
            raise ValueError(
                f"Invalid restaurant for dish {dish['id']}"
            )

    print("Dataset validation passed.")


def upsert_records(db, model, records, batch_size=250):
    table = model.__table__

    for start in range(0, len(records), batch_size):
        batch = records[start:start + batch_size]

        statement = insert(table).values(batch)

        update_columns = {
            column.name: statement.excluded[column.name]
            for column in table.columns
            if not column.primary_key
        }

        statement = statement.on_conflict_do_update(
            index_elements=[table.c.id],
            set_=update_columns,
        )

        db.execute(statement)


def seed_database():
    print("Loading Twiggy Genie dataset...")

    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    validate_dataset(restaurants, dishes)

    with SessionLocal.begin() as db:
        print("Seeding restaurants...")
        upsert_records(db, Restaurant, restaurants)

        print("Seeding dishes...")
        upsert_records(db, Dish, dishes)

        restaurant_count = db.scalar(
            select(func.count()).select_from(Restaurant)
        )

        dish_count = db.scalar(
            select(func.count()).select_from(Dish)
        )

    print("\nDatabase seeding completed.")
    print(f"Restaurants: {restaurant_count}")
    print(f"Dishes: {dish_count}")


if __name__ == "__main__":
    try:
        seed_database()

    except SQLAlchemyError as exc:
        print("\nDatabase seeding failed.")
        print(getattr(exc, "orig", exc))
        raise SystemExit(1)

    except Exception as exc:
        print("\nSeeding failed.")
        print(str(exc))
        raise SystemExit(1)