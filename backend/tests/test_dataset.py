
import json
from collections import Counter
from pathlib import Path


DATA_DIR = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "twiggy_genie_v1"
)


def load_data(filename):
    with (DATA_DIR / filename).open(
        "r", encoding="utf-8"
    ) as file:
        return json.load(file)


restaurants = load_data("restaurants.json")
dishes = load_data("dishes.json")
intents = load_data("intents.json")


def test_restaurant_count():
    assert len(restaurants) == 120


def test_dish_count():
    assert len(dishes) == 3000


def test_intent_count():
    assert len(intents) == 40


def test_unique_restaurant_ids():
    ids = [item["id"] for item in restaurants]
    assert len(ids) == len(set(ids))


def test_unique_dish_ids():
    ids = [item["id"] for item in dishes]
    assert len(ids) == len(set(ids))


def test_restaurant_ids_preserved():
    expected = {
        f"R{i:03d}" for i in range(1, 121)
    }

    assert {
        item["id"] for item in restaurants
    } == expected


def test_dish_ids_preserved():
    expected = {
        f"D{i:04d}" for i in range(1, 3001)
    }

    assert {
        item["id"] for item in dishes
    } == expected


def test_valid_restaurant_references():
    restaurant_ids = {
        item["id"] for item in restaurants
    }

    assert all(
        dish["restaurant_id"] in restaurant_ids
        for dish in dishes
    )


def test_dishes_per_restaurant():
    counts = Counter(
        dish["restaurant_id"] for dish in dishes
    )

    assert len(counts) == 120
    assert all(count == 25 for count in counts.values())


def test_valid_veg_types():
    assert all(
        dish["veg_type"] in {"veg", "egg", "nonveg"}
        for dish in dishes
    )


def test_valid_spice_levels():
    assert all(
        0 <= dish["spice_level"] <= 5
        for dish in dishes
    )


def test_valid_prices():
    assert all(
        dish["price"] >= 0
        for dish in dishes
    )


def test_allergens_are_lists():
    assert all(
        isinstance(dish["allergens"], list)
        for dish in dishes
    )


def test_valid_preparation_time():
    assert all(
        dish["prep_minutes"] > 0
        for dish in dishes
    )
