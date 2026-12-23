
import math


EARTH_RADIUS_KM = 6371
AVERAGE_SPEED_KMPH = 20
ROAD_DISTANCE_FACTOR = 1.3
DELIVERY_BUFFER_MINUTES = 5
DELIVERY_FEE = 30


def haversine_distance(
    lat1: float,
    lng1: float,
    lat2: float,
    lng2: float,
) -> float:

    lat1, lng1, lat2, lng2 = map(
        math.radians,
        [lat1, lng1, lat2, lng2],
    )

    dlat = lat2 - lat1
    dlng = lng2 - lng1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlng / 2) ** 2
    )

    a = max(0.0, min(1.0, a))

    return (
        2 * EARTH_RADIUS_KM
        * math.asin(math.sqrt(a))
    )


def calculate_delivery(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float,
    user_lng: float,
    prep_minutes: int,
) -> dict:

    distance = haversine_distance(
        restaurant_lat,
        restaurant_lng,
        user_lat,
        user_lng,
    )

    road_distance = distance * ROAD_DISTANCE_FACTOR

    travel_minutes = math.ceil(
        road_distance / AVERAGE_SPEED_KMPH * 60
    )

    eta = (
        prep_minutes
        + travel_minutes
        + DELIVERY_BUFFER_MINUTES
    )

    return {
        "distance_km": round(distance, 2),
        "estimated_road_distance_km": round(
            road_distance, 2
        ),
        "prep_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "eta_minutes": eta,
        "delivery_fee": DELIVERY_FEE,
    }
