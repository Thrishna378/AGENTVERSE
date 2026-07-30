from app.agents.dispatch.services.geo import haversine_km


def test_distance_between_identical_points_is_zero():
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == 0.0


def test_distance_is_symmetric():
    a_to_b = haversine_km(12.9716, 77.5946, 13.0827, 80.2707)
    b_to_a = haversine_km(13.0827, 80.2707, 12.9716, 77.5946)
    assert a_to_b == b_to_a


def test_known_distance_bangalore_to_chennai():
    # Bangalore <-> Chennai is roughly 290 km as the crow flies.
    distance = haversine_km(12.9716, 77.5946, 13.0827, 80.2707)
    assert 280 <= distance <= 300


def test_small_offsets_produce_small_distances():
    distance = haversine_km(12.9716, 77.5946, 12.9726, 77.5956)
    assert 0 < distance < 2
