"""The area an area tool searches: a bounding box, or a circle around a point.

Upstream services are always asked for the square envelope of the area. For a circle,
features are then kept only if their geometry comes within the radius of the centre,
either by the client (`SearchArea.locate`) or by the server (WFS `DWITHIN`, ArcGIS
`distance`) when the response carries no geometry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from shapely.errors import GEOSException
from shapely.geometry import Point, box, shape

BBoxTM35FIN = tuple[float, float, float, float]

# Fetched per layer for a circle search: the circle covers about 79% of its square, so
# the first `limit` features of the square are not the first `limit` inside the circle.
CIRCLE_CANDIDATES = 100


@dataclass(frozen=True)
class SearchArea:
    """A search area in EPSG:3067: `bbox` is the envelope; `centre`/`radius_m` set a circle."""

    bbox: BBoxTM35FIN
    centre: tuple[float, float] | None = None
    radius_m: float | None = None

    @property
    def is_circle(self) -> bool:
        return self.centre is not None and self.radius_m is not None

    def buffered(self, metres: float) -> SearchArea:
        """The same area widened by `metres` on every side (a larger circle or bbox)."""
        if metres <= 0:
            return self
        min_e, min_n, max_e, max_n = self.bbox
        return SearchArea(
            bbox=(min_e - metres, min_n - metres, max_e + metres, max_n + metres),
            centre=self.centre,
            radius_m=self.radius_m + metres if self.radius_m is not None else None,
        )

    def locate(self, geometry: Any) -> tuple[bool, float | None]:
        """Return (inside, distance_m) for an EPSG:3067 GeoJSON geometry.

        `distance_m` is the distance from the circle centre to the nearest part of the
        geometry (0 when the centre lies inside it), or None for a bbox search. Features
        with missing or unreadable geometry are kept, with no distance.
        """
        if not geometry:
            return True, None
        try:
            geom = shape(geometry)
            if geom.is_empty:
                return True, None
            if self.centre is not None and self.radius_m is not None:
                distance = float(geom.distance(Point(*self.centre)))
                return distance <= self.radius_m + 0.01, round(distance, 1)
            return bool(geom.intersects(box(*self.bbox))), None
        except (GEOSException, ValueError, TypeError, AttributeError, KeyError, IndexError):
            return True, None
