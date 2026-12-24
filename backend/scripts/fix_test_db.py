
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.engine import make_url

from app.core.config import settings


def fix_test_database():
    test_url = make_url(settings.DATABASE_URL).set(
        database="twiggy_genie_test"
    )

    engine = create_engine(
        test_url,
        pool_pre_ping=True,
    )

    try:
        with engine.begin() as conn:
            database = conn.execute(
                text("SELECT current_database()")
            ).scalar_one()

            # Safety check: never modify the main database
            if database != "twiggy_genie_test":
                raise RuntimeError(
                    "Operation blocked: Not the test database."
                )

            print(f"Connected to: {database}")

            conn.execute(
                text("""
                    ALTER TABLE carts
                    ADD COLUMN IF NOT EXISTS constraints
                    JSONB NOT NULL DEFAULT '{}'::jsonb
                """)
            )

            columns = inspect(conn).get_columns("carts")

            print("\nCart table columns:")

            for column in columns:
                print(
                    f" - {column['name']}: {column['type']}"
                )

            if "constraints" not in [
                column["name"] for column in columns
            ]:
                raise RuntimeError(
                    "Constraints column is still missing."
                )

        print("\nTest database updated successfully.")
        print("Constraints column verified.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    fix_test_database()
