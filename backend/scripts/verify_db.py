
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.models import Restaurant, Dish


def verify_database():
    with SessionLocal() as db:
        restaurant_count = db.scalar(
            select(func.count()).select_from(Restaurant)
        )

        dish_count = db.scalar(
            select(func.count()).select_from(Dish)
        )

        city_count = db.scalar(
            select(func.count(func.distinct(Restaurant.city)))
        )

        open_restaurants = db.scalar(
            select(func.count())
            .select_from(Restaurant)
            .where(Restaurant.is_open.is_(True))
        )

        invalid_dishes = db.scalar(
            select(func.count())
            .select_from(Dish)
            .outerjoin(
                Restaurant,
                Dish.restaurant_id == Restaurant.id,
            )
            .where(Restaurant.id.is_(None))
        )

        menu_counts = db.execute(
            select(
                Restaurant.id,
                func.count(Dish.id),
            )
            .outerjoin(Dish)
            .group_by(Restaurant.id)
        ).all()

        restaurant = db.get(Restaurant, "R001")
        dish = db.get(Dish, "D0001")

        print("DATABASE VERIFICATION")
        print("-" * 40)

        print(f"Restaurants: {restaurant_count}")
        print(f"Dishes: {dish_count}")
        print(f"Cities: {city_count}")
        print(f"Open restaurants: {open_restaurants}")
        print(f"Orphan dishes: {invalid_dishes}")

        assert restaurant_count == 120
        assert dish_count == 3000
        assert city_count == 6
        assert invalid_dishes == 0

        assert all(
            count == 25 for _, count in menu_counts
        )

        assert restaurant is not None
        assert dish is not None
        assert dish.restaurant_id == restaurant.id

        print("\nSample Restaurant:")
        print(restaurant.id, restaurant.name)

        print("\nSample Dish:")
        print(dish.id, dish.name, dish.price)

        print("\nAll database verification checks passed.")


if __name__ == "__main__":
    verify_database()
