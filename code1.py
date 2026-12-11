#!/usr/bin/env python3
"""Match 2012 Capital Bikeshare stations to the official GBFS station table."""

import argparse
import csv
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
TRIP_STATIONS = (
    ("Start station number", "Start station"),
    ("End station number", "End station"),
)


def normalize_name(value):
    value = unicodedata.normalize("NFKC", value or "").casefold()
    return re.sub(r"[^a-z0-9]+", "", value)


def read_gbfs(path):
    payload = json.loads(path.read_text(encoding="utf-8"))
    stations = payload.get("data", {}).get("stations")
    if not isinstance(stations, list):
        raise ValueError(f"{path} does not contain data.stations")

    by_id = {}
    by_name = defaultdict(list)
    for row in stations:
        station_id = str(row.get("short_name", "")).strip()
        try:
            longitude = float(row["lon"])
            latitude = float(row["lat"])
        except (KeyError, TypeError, ValueError):
            continue
        if not station_id or not (-77.3 <= longitude <= -76.8 and 38.7 <= latitude <= 39.1):
            continue
        point = {
            "longitude": longitude,
            "latitude": latitude,
            "station_name": str(row.get("name", "")).strip(),
            "match_method": "gbfs_station_id",
            "confidence": 100,
        }
        by_id.setdefault(station_id, point)
        name_key = normalize_name(point["station_name"])
        if name_key:
            by_name[name_key].append(point)
    return by_id, by_name


def collect_trip_stations(files):
    usage = Counter()
    names = defaultdict(Counter)
    for path in files:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source)
            missing = {column for pair in TRIP_STATIONS for column in pair} - set(reader.fieldnames or [])
            if missing:
                raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
            for row in reader:
                for id_column, name_column in TRIP_STATIONS:
                    station_id = (row.get(id_column) or "").strip()
                    if not station_id:
                        continue
                    station_name = (row.get(name_column) or "").strip()
                    usage[station_id] += 1
                    if station_name:
                        names[station_id][station_name] += 1
    return usage, names


def unique_name_match(candidates):
    distinct = {
        (round(row["longitude"], 6), round(row["latitude"], 6))
        for row in candidates
    }
    if len(distinct) != 1:
        return None
    return candidates[0]


def generate_lookup(trips_dir, gbfs_path, output_path, geocode_missing):
    trip_files = sorted(trips_dir.glob("*.csv"))
    if not trip_files:
        raise ValueError(f"No 2012 trip CSV files found in {trips_dir}")
    if not gbfs_path.is_file():
        raise ValueError(f"Official GBFS station file not found: {gbfs_path}")

    by_id, by_name = read_gbfs(gbfs_path)
    usage, names = collect_trip_stations(trip_files)
    cached_geocodes = {}
    if output_path.is_file():
        with output_path.open("r", encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                if row.get("match_method") != "arcgis_geocoding":
                    continue
                try:
                    point = {
                        "longitude": float(row["longitude"]),
                        "latitude": float(row["latitude"]),
                        "match_method": "arcgis_geocoding",
                        "confidence": float(row["confidence"]),
                    }
                except (KeyError, TypeError, ValueError):
                    continue
                if (
                    point["confidence"] >= 80
                    and -77.3 <= point["longitude"] <= -76.8
                    and 38.7 <= point["latitude"] <= 39.1
                ):
                    cached_geocodes[row.get("station_name", "")] = point
    matched = {}
    unresolved_names = {}
    methods = Counter()
    for station_id in usage:
        station_name = names[station_id].most_common(1)[0][0] if names[station_id] else ""
        point = by_id.get(station_id)
        if point:
            matched[station_id] = {**point, "station_name": station_name or point["station_name"]}
            methods["gbfs_station_id"] += 1
            continue
        point = unique_name_match(by_name.get(normalize_name(station_name), []))
        if point:
            matched[station_id] = {**point, "station_name": station_name, "match_method": "gbfs_exact_name"}
            methods["gbfs_exact_name"] += 1
            continue
        unresolved_names[station_id] = station_name

    if geocode_missing and unresolved_names:
        from code2 import geocode_station_names

        names_to_geocode = sorted(set(unresolved_names.values()))
        geocoded = {
            name: cached_geocodes[name]
            for name in names_to_geocode
            if name in cached_geocodes
        }
        geocoded.update(
            geocode_station_names([name for name in names_to_geocode if name not in geocoded])
        )
        for station_id, station_name in unresolved_names.items():
            point = geocoded.get(station_name)
            if point:
                matched[station_id] = {**point, "station_name": station_name}
                methods["arcgis_geocoding"] += 1

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(
            destination,
            fieldnames=[
                "station_id",
                "longitude",
                "latitude",
                "station_name",
                "match_method",
                "confidence",
            ],
        )
        writer.writeheader()
        for station_id in sorted(matched):
            point = matched[station_id]
            writer.writerow(
                {
                    "station_id": station_id,
                    "longitude": f"{point['longitude']:.7f}",
                    "latitude": f"{point['latitude']:.7f}",
                    "station_name": point["station_name"],
                    "match_method": point["match_method"],
                    "confidence": point["confidence"],
                }
            )

    total_endpoints = sum(usage.values())
    matched_endpoints = sum(usage[station_id] for station_id in matched)
    summary = {
        "gbfs_station_ids_in_dc_area": len(by_id),
        "historical_station_ids": len(usage),
        "matched_station_ids": len(matched),
        "unmatched_station_ids": len(usage) - len(matched),
        "total_trip_endpoints": total_endpoints,
        "matched_trip_endpoints": matched_endpoints,
        "endpoint_match_rate": round(matched_endpoints / total_endpoints, 6) if total_endpoints else 0,
        "matches_by_method": dict(methods),
        "geocoded_matches": [
            {
                "station_id": station_id,
                "station_name": matched[station_id]["station_name"],
                "longitude": matched[station_id]["longitude"],
                "latitude": matched[station_id]["latitude"],
                "confidence": matched[station_id]["confidence"],
            }
            for station_id in matched
            if matched[station_id]["match_method"] == "arcgis_geocoding"
        ],
        "unmatched": [
            {
                "station_id": station_id,
                "station_name": unresolved_names[station_id],
                "endpoint_count": usage[station_id],
            }
            for station_id in sorted(set(usage) - set(matched), key=lambda key: -usage[key])
        ],
    }
    summary_path = output_path.with_name("station_match_summary.json")
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        f"Stations matched: {len(matched)}/{len(usage)}; "
        f"trip endpoints matched: {matched_endpoints:,}/{total_endpoints:,} "
        f"({summary['endpoint_match_rate']:.2%})."
    )
    print(f"Match methods: {dict(methods)}")
    print(f"Coordinate lookup: {output_path}")
    print(f"Match audit: {summary_path}")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trips-dir", type=Path, default=ROOT / "2012-capitalbikeshare-tripdata")
    parser.add_argument("--gbfs", type=Path, default=ROOT / "station_information.json")
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "station_coordinates.csv")
    parser.add_argument(
        "--geocode-missing",
        action="store_true",
        help="Use ArcGIS geocoding for stations not matched by ID or exact name.",
    )
    args = parser.parse_args()
    try:
        generate_lookup(args.trips_dir, args.gbfs, args.output, args.geocode_missing)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"Station matching failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
