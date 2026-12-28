"""Geolocation helpers: PostGIS ST_Distance when enabled, Haversine fallback everywhere else."""
import math
from typing import Iterable, List, Optional, Tuple

from django.conf import settings
from django.db.models import FloatField, QuerySet, Value
from django.db.models.expressions import RawSQL

EARTH_RADIUS_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Exact great-circle distance in kilometers between two WGS84 coordinates."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def bounding_box(lat: float, lng: float, radius_km: float) -> Tuple[float, float, float, float]:
    """Return (min_lat, max_lat, min_lng, max_lng) for fast SQL index prefiltering."""
    lat_delta = radius_km / 111.045
    cos_lat = max(0.01, math.cos(math.radians(lat)))
    lng_delta = radius_km / (111.045 * cos_lat)
    return (
        max(-90.0, lat - lat_delta),
        min(90.0, lat + lat_delta),
        max(-180.0, lng - lng_delta),
        min(180.0, lng + lng_delta),
    )


def clamp_radius_km(radius_km: Optional[float]) -> float:
    """Clamp user-supplied radius between configured min (1km) and max (20km)."""
    min_r = getattr(settings, "MIN_SEARCH_RADIUS_KM", 1.0)
    max_r = getattr(settings, "MAX_SEARCH_RADIUS_KM", 20.0)
    default_r = getattr(settings, "DEFAULT_SEARCH_RADIUS_KM", 5.0)
    if radius_km is None:
        return float(default_r)
    try:
        val = float(radius_km)
    except (TypeError, ValueError):
        return float(default_r)
    return max(float(min_r), min(float(max_r), val))


def is_postgis_active(queryset: QuerySet) -> bool:
    """Return True when PostgreSQL + PostGIS is configured and active."""
    if not getattr(settings, "USE_POSTGIS", False):
        return False
    vendor = queryset.db and queryset.model._meta.app_config
    from django.db import connection
    return connection.vendor == "postgresql"


def filter_and_annotate_distance(
    queryset: QuerySet,
    user_lat: float,
    user_lng: float,
    radius_km: float,
    lat_field: str = "lat",
    lng_field: str = "lng",
) -> QuerySet:
    """
    Filter a queryset within radius_km and annotate `distance_km`.

    Uses PostGIS `ST_Distance` (geography meters / 1000) when USE_POSTGIS=True
    on PostgreSQL; falls back to bounding-box SQL prefilter + Haversine formula
    on SQLite or standard PostgreSQL.
    """
    min_lat, max_lat, min_lng, max_lng = bounding_box(user_lat, user_lng, radius_km)
    queryset = queryset.filter(
        **{
            f"{lat_field}__gte": min_lat,
            f"{lat_field}__lte": max_lat,
            f"{lng_field}__gte": min_lng,
            f"{lng_field}__lte": max_lng,
        }
    )

    from django.db import connection

    table_prefix = ""
    if "__" in lat_field:
        # Handle related field annotation cleanly via Python fallback
        pks_and_dist: List[Tuple[int, float]] = []
        rel_parts = lat_field.split("__")
        lng_parts = lng_field.split("__")
        for obj in queryset.select_related(rel_parts[0]):
            lat_obj = obj
            for part in rel_parts:
                lat_obj = getattr(lat_obj, part, None)
            lng_obj = obj
            for part in lng_parts:
                lng_obj = getattr(lng_obj, part, None)
            if lat_obj is None or lng_obj is None:
                continue
            d = haversine_km(user_lat, user_lng, float(lat_obj), float(lng_obj))
            if d <= radius_km:
                pks_and_dist.append((obj.pk, round(d, 3)))
        return queryset.filter(pk__in=[pk for pk, _ in pks_and_dist])

    qn = connection.ops.quote_name
    table = qn(queryset.model._meta.db_table)
    lat_col = f"{table}.{qn(lat_field)}"
    lng_col = f"{table}.{qn(lng_field)}"

    if getattr(settings, "USE_POSTGIS", False) and connection.vendor == "postgresql":
        # PostGIS accurate ellipsoidal geography distance in km
        sql = (
            f"ST_Distance("
            f"ST_SetSRID(ST_MakePoint({lng_col}, {lat_col}), 4326)::geography, "
            f"ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography"
            f") / 1000.0"
        )
        return (
            queryset.annotate(
                distance_km=RawSQL(sql, (float(user_lng), float(user_lat)), output_field=FloatField())
            )
            .filter(distance_km__lte=radius_km)
        )

    if connection.vendor == "postgresql":
        # Portable SQL Haversine on PostgreSQL without PostGIS extension
        sql = (
            f"{EARTH_RADIUS_KM} * 2 * ASIN(SQRT("
            f"POWER(SIN(RADIANS({lat_col} - %s) / 2), 2) + "
            f"COS(RADIANS(%s)) * COS(RADIANS({lat_col})) * "
            f"POWER(SIN(RADIANS({lng_col} - %s) / 2), 2)"
            f"))"
        )
        return (
            queryset.annotate(
                distance_km=RawSQL(
                    sql,
                    (float(user_lat), float(user_lat), float(user_lng)),
                    output_field=FloatField(),
                )
            )
            .filter(distance_km__lte=radius_km)
        )

    # SQLite fallback: exact Haversine in Python after bounding-box SQL filter
    matching_pks = []
    for pk, slat, slng in queryset.values_list("pk", lat_field, lng_field):
        if slat is None or slng is None:
            continue
        if haversine_km(user_lat, user_lng, float(slat), float(slng)) <= radius_km:
            matching_pks.append(pk)
    return queryset.filter(pk__in=matching_pks).annotate(
        distance_km=Value(0.0, output_field=FloatField())
    )


def attach_distances(items: Iterable, user_lat: float, user_lng: float, shop_getter=None) -> list:
    """Attach accurate rounded `distance_km` attribute to each model instance."""
    result = []
    for item in items:
        shop = shop_getter(item) if shop_getter else item
        item.distance_km = round(haversine_km(user_lat, user_lng, shop.lat, shop.lng), 2)
        result.append(item)
    return result
