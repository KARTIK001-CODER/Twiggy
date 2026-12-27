import math

EARTH_RADIUS_KM = 6371.0
ROAD_DETOUR_FACTOR = 1.4  # Accounts for straight-line vs. urban road network distance
AVG_DELIVERY_SPEED_KMH = 22.0
MIN_TRAVEL_MINUTES = 5


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * c


def estimate_travel_minutes(
    restaurant_lat: float,
    restaurant_lng: float,
    delivery_lat: float,
    delivery_lng: float,
) -> int:
    """Estimate road travel time in minutes from straight-line coordinates."""
    straight_km = haversine_km(restaurant_lat, restaurant_lng, delivery_lat, delivery_lng)
    routed_km = straight_km * ROAD_DETOUR_FACTOR
    raw_minutes = (routed_km / AVG_DELIVERY_SPEED_KMH) * 60.0
    return max(MIN_TRAVEL_MINUTES, math.ceil(raw_minutes))


def estimate_delivery_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    delivery_lat: float,
    delivery_lng: float,
) -> int:
    """Compute total delivery ETA = prep_minutes + estimated travel_minutes."""
    travel = estimate_travel_minutes(
        restaurant_lat=restaurant_lat,
        restaurant_lng=restaurant_lng,
        delivery_lat=delivery_lat,
        delivery_lng=delivery_lng,
    )
    return max(0, prep_minutes) + travel
