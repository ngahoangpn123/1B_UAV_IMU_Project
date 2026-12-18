
import numpy as np
from src.data_generator.extensions.validation import validate_waypoints

position = np.array([0.0, 0.0, 1.0])

tests = [
    ("valid", {
        "points": [[1, 0, 1], [2, 0, 1]],
        "durations": [2, 2]
    }, True),

    ("missing_duration", {
        "points": [[1, 0, 1], [2, 0, 1]],
        "durations": [2]
    }, False),

    ("zero_duration", {
        "points": [[1, 0, 1], [2, 0, 1]],
        "durations": [2, 0]
    }, False),

    ("negative_duration", {
        "points": [[1, 0, 1], [2, 0, 1]],
        "durations": [2, -1]
    }, False),

    ("invalid_shape", {
        "points": [[1, 0], [2, 0, 1]],
        "durations": [2, 2]
    }, False),

    ("nan_point", {
        "points": [[1, 0, 1], [float("nan"), 0, 1]],
        "durations": [2, 2]
    }, False),

    ("empty_points", {
        "points": [],
        "durations": []
    }, False),
]

for name, segment, expected in tests:
    try:
        result = validate_waypoints(segment, position)
        passed = result == expected
    except ValueError:
        passed = expected is False

    print(f"{name}: {'PASS' if passed else 'FAIL'}")
