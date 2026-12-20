"""GPS <-> position along the corridor.

The corridor is a straight east-west road. Position x is metres east of
junction J1's centre. The demo origin is a placeholder point in Chennai; to put
the demo on a real street, use the driver page's "anchor here" button, which
treats the phone's current GPS point as the start of the route heading east.
"""
from __future__ import annotations

import math
from typing import Optional, Tuple

DEMO_LAT0, DEMO_LON0 = 13.0000, 80.2000        # placeholder demo coordinates
M_PER_DEG_LAT = 111_320.0
MAX_OFF_ROUTE_M = 80.0


def m_per_deg_lon(lat: float) -> float:
    return M_PER_DEG_LAT * math.cos(math.radians(lat))


def xy_to_latlon(x: float, lat0: float = DEMO_LAT0, lon0: float = DEMO_LON0) -> Tuple[float, float]:
    return lat0, lon0 + x / m_per_deg_lon(lat0)


def latlon_to_x(lat: float, lon: float, lat0: float = DEMO_LAT0, lon0: float = DEMO_LON0,
                x0: float = 0.0) -> Tuple[float, float]:
    """Returns (x along corridor, distance off the road in metres)."""
    x = x0 + (lon - lon0) * m_per_deg_lon(lat0)
    off = abs(lat - lat0) * M_PER_DEG_LAT
    return x, off
