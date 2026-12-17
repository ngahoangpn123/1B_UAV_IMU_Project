
import numpy as np


def validate_waypoints(segment, current_position):
    """
    Validate waypoint segment input without modifying
    the shared data generator.
    """

    # Validate current position
    p0 = np.asarray(current_position, dtype=float)

    if p0.shape != (3,) or not np.all(np.isfinite(p0)):
        raise ValueError(
            "current_position must be a finite 3D vector"
        )

    # Validate points
    if "points" not in segment:
        raise ValueError("Missing required field: points")

    try:
        points = np.asarray(segment["points"], dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "points must be a numeric array with shape (K, 3)"
        ) from exc

    if points.ndim != 2 or points.shape[1] != 3:
        raise ValueError("points must have shape (K, 3)")

    if len(points) < 1:
        raise ValueError("At least one waypoint is required")

    if not np.all(np.isfinite(points)):
        raise ValueError("points must contain only finite values")

    all_points = np.vstack([p0, points])
    num_legs = len(all_points) - 1

    # Validate durations or speed
    if "durations" in segment:
        try:
            durations = np.asarray(
                segment["durations"], dtype=float
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "durations must be numeric"
            ) from exc

        if durations.ndim != 1:
            raise ValueError("durations must be a 1D array")

        if len(durations) != num_legs:
            raise ValueError(
                f"Expected {num_legs} durations, "
                f"received {len(durations)}"
            )

    else:
        try:
            speed = float(segment.get("speed", 2.0))
        except (TypeError, ValueError) as exc:
            raise ValueError("speed must be numeric") from exc

        if not np.isfinite(speed) or speed <= 0:
            raise ValueError(
                "speed must be positive and finite"
            )

    if "durations" in segment:
        if not np.all(np.isfinite(durations)):
            raise ValueError(
                "durations must contain only finite values"
            )

        if np.any(durations <= 0):
            raise ValueError(
                "all durations must be greater than zero"
            )

    return True
