#!/usr/bin/env python3
"""ArcGIS fallback for historical station names absent from the current GBFS feed."""

import time


def in_service_area(latitude, longitude):
    return 38.7 <= latitude <= 39.1 and -77.3 <= longitude <= -76.8


def geocode_station_names(names):
    from geopy.exc import GeocoderServiceError, GeocoderTimedOut
    from geopy.geocoders import ArcGIS

    geolocator = ArcGIS(timeout=15)
    results = {}
    for name in names:
        queries = [f"{name}, Washington, DC"]
        if "army navy" in name.casefold():
            queries.append(f"{name}, Arlington, VA")
        for query in queries:
            try:
                location = geolocator.geocode(query, exactly_one=True)
            except (GeocoderServiceError, GeocoderTimedOut) as error:
                print(f"Geocoding failed for {query!r}: {error}")
                location = None
            if location is None:
                continue
            latitude = float(location.latitude)
            longitude = float(location.longitude)
            score = float(location.raw.get("score", 0))
            if score >= 80 and in_service_area(latitude, longitude):
                results[name] = {
                    "longitude": longitude,
                    "latitude": latitude,
                    "match_method": "arcgis_geocoding",
                    "confidence": score,
                }
                print(f"Geocoded {name!r}: score={score:g}, {latitude:.6f}, {longitude:.6f}")
                break
        time.sleep(1)
    return results
