#!/usr/bin/env python3
"""Export the Capital Bikeshare OD map and weekday peak profiles for every zone."""

import argparse
import csv
import json
import re
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TRIP_COLUMNS = ("Start date", "End date", "Start station number", "End station number")
STATION_COLUMNS = ("station_id", "longitude", "latitude")


def check_inputs(trips_dir, station_path):
    files = sorted(trips_dir.glob("*.csv"))
    if not files:
        raise ValueError(f"No trip CSV files found in {trips_dir}")
    if not station_path.is_file():
        raise ValueError(
            f"Station coordinate lookup not found: {station_path}\n"
            "Expected CSV columns: station_id,longitude,latitude. "
            "The supplied 2012 trip files contain station IDs/names but no coordinates."
        )
    with station_path.open("r", encoding="utf-8-sig", newline="") as source:
        missing = set(STATION_COLUMNS) - set(next(csv.reader(source), []))
    if missing:
        raise ValueError(f"{station_path} is missing columns: {', '.join(sorted(missing))}")
    for path in files:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            missing = set(TRIP_COLUMNS) - set(next(csv.reader(source), []))
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
    return files


def station_key(series):
    return series.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)


def count_station_trips(files, chunksize):
    import pandas as pd

    counts = Counter()
    for path in files:
        for chunk in pd.read_csv(
            path,
            usecols=["Start station number", "End station number"],
            dtype={"Start station number": "string", "End station number": "string"},
            chunksize=chunksize,
        ):
            starts = station_key(chunk["Start station number"])
            ends = station_key(chunk["End station number"])
            counts.update(starts.dropna().tolist())
            counts.update(ends.dropna().tolist())
    return counts


def count_peaks(counts, zones, times, direction):
    weekday = times.dt.dayofweek < 5
    hours = times.dt.hour
    for period, first_hour in (("am", 7), ("pm", 16)):
        peak = weekday & hours.between(first_hour, first_hour + 2)
        for zone, count in zones[peak].value_counts().items():
            counts[int(zone), period, direction] += int(count)


def build_profiles(station_points, centers, peaks):
    import pandas as pd

    rows = []
    for zone, stations in station_points.groupby("cluster_id", sort=True):
        row = {"cluster_id": int(zone), "station_ids": "|".join(sorted(stations.station_id))}
        labels = []
        for period in ("am", "pm"):
            arrivals = peaks[zone, period, "arrivals"]
            departures = peaks[zone, period, "departures"]
            total = arrivals + departures
            net = arrivals - departures
            if total < 30:
                direction = "low sample"
            elif 5 * net >= total:
                direction = "inflow"
            elif 5 * net <= -total:
                direction = "outflow"
            else:
                direction = "balanced"
            row[f"{period}_arrivals"] = arrivals
            row[f"{period}_departures"] = departures
            row[f"{period}_net_share"] = round(net / total, 4) if total else None
            labels.append(f"{period.upper()} {direction}")
        row["profile"] = " / ".join(labels)
        rows.append(row)
    return pd.DataFrame(rows).merge(centers, on="cluster_id", validate="one_to_one")


def aggregate_trips(files, station_to_zone, top_zones, chunksize, min_trips):
    import pandas as pd

    totals = Counter()
    peaks = Counter()
    daily = defaultdict(Counter)
    for path in files:
        for chunk in pd.read_csv(
            path,
            usecols=list(TRIP_COLUMNS),
            dtype={"Start station number": "string", "End station number": "string"},
            chunksize=chunksize,
        ):
            origin = station_key(chunk["Start station number"]).map(station_to_zone)
            destination = station_key(chunk["End station number"]).map(station_to_zone)
            starts = pd.to_datetime(chunk["Start date"], errors="coerce")
            ends = pd.to_datetime(chunk["End date"], errors="coerce")
            count_peaks(peaks, origin, starts, "departures")
            count_peaks(peaks, destination, ends, "arrivals")
            hours = starts.dt.hour
            for day in starts.dt.normalize().dropna().unique():
                daily.setdefault(pd.Timestamp(day).date().isoformat(), Counter())
            valid = (
                origin.notna()
                & destination.notna()
                & hours.notna()
                & origin.isin(top_zones)
                & destination.isin(top_zones)
                & origin.ne(destination)
            )
            grouped = (
                pd.DataFrame(
                    {
                        "origin_cluster": origin[valid].astype(int),
                        "dest_cluster": destination[valid].astype(int),
                        "hour": hours[valid].astype(int),
                        "day": starts[valid].dt.normalize(),
                    }
                )
                .groupby(["day", "hour", "origin_cluster", "dest_cluster"])
                .size()
            )
            for day, group in grouped.groupby(level="day"):
                counts = daily[day.date().isoformat()]
                for (_, hour, origin_id, dest_id), count in group.items():
                    counts[hour, origin_id, dest_id] += int(count)
                    totals[origin_id, dest_id, hour] += int(count)

    return [
        {
            "origin_cluster": origin,
            "dest_cluster": destination,
            "hour": hour,
            "trip_count": count,
        }
        for (origin, destination, hour), count in totals.items()
        if count >= min_trips
    ], peaks, daily


def write_daily_data(daily, directory):
    """Load one month per request. Each day has 24 arrays of origin, destination, count triples."""
    directory.mkdir(parents=True, exist_ok=True)
    months = defaultdict(dict)
    for day, counts in sorted(daily.items()):
        hours = [[] for _ in range(24)]
        for (hour, origin, destination), count in sorted(counts.items()):
            hours[hour].extend((origin, destination, count))
        months[day[:7]][day] = hours
    for month, days in months.items():
        (directory / f"{month}.json").write_text(json.dumps(days, separators=(",", ":")), encoding="utf-8")


def build_kepler_map(zone_geojson, flows, output_path, daily):
    from keplergl import KeplerGl

    if not daily:
        raise ValueError("No valid departure dates were found in the input files.")

    config = {
        "version": "v1",
        "config": {
            "visState": {
                "layers": [
                    {
                        "id": "od-arcs",
                        "type": "arc",
                        "config": {
                            "dataId": "OD Flows",
                            "label": "Hourly OD flows",
                            "color": [255, 154, 85],
                            "columns": {
                                "lat0": "o_lat",
                                "lng0": "o_lng",
                                "lat1": "d_lat",
                                "lng1": "d_lng",
                            },
                            "isVisible": True,
                            "visConfig": {
                                "opacity": 0.75,
                                "thickness": 2,
                                "sizeRange": [1, 8],
                                "targetColor": [73, 201, 213],
                                "colorRange": {
                                    "name": "Orange Teal",
                                    "type": "sequential",
                                    "category": "Custom",
                                    "colors": ["#f97316", "#fbbf24", "#22d3ee"],
                                },
                                "enable3d": True,
                                "elevationScale": 5,
                                "elevationRange": [0, 1200],
                            },
                        },
                        "visualChannels": {
                            "colorField": {"name": "trip_count", "type": "integer"},
                            "colorScale": "quantile",
                            "sizeField": {"name": "trip_count", "type": "integer"},
                            "sizeScale": "sqrt",
                            "heightField": {"name": "trip_count", "type": "integer"},
                            "heightScale": "sqrt",
                        },
                    },
                    {
                        "id": "parking-zones",
                        "type": "geojson",
                        "config": {
                            "dataId": "Parking Zones",
                            "label": "Parking zones",
                            "color": [73, 201, 213],
                            "columns": {"geojson": "geometry"},
                            "isVisible": True,
                            "visConfig": {
                                "opacity": 0.18,
                                "strokeOpacity": 0.75,
                                "thickness": 1,
                                "filled": True,
                                "stroked": True,
                                "enable3d": False,
                            },
                        },
                        "visualChannels": {},
                    },
                ],
                "filters": [],
                "layerBlending": "additive",
            },
            "mapState": {
                "latitude": 38.9,
                "longitude": -77.03,
                "zoom": 10,
                "bearing": 0,
                "pitch": 45,
                "dragRotate": True,
            },
        },
    }

    # Use Kepler's renderer and store bootstrap. The date controls supply the selected data.
    map_view = KeplerGl(height=800, config=config, theme="dark", app_name="Capital Bikeshare OD Flows")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        base_map = Path(temporary) / "base.html"
        map_view.save_to_html(file_name=str(base_map))
        html = base_map.read_text(encoding="utf-8")
    data_dir = output_path.with_name(output_path.stem + "_data")
    write_daily_data(daily, data_dir)
    annual = [[] for _ in range(24)]
    for row in flows:
        annual[row["hour"]].extend((row["origin_cluster"], row["dest_cluster"], row["trip_count"]))
    (data_dir / "annual.json").write_text(json.dumps(annual, separators=(",", ":")), encoding="utf-8")
    template = (Path(__file__).with_name("od_date_controls.html")).read_text(encoding="utf-8")
    # Replace the exporter’s one-time dataset dispatch, retaining its application bootstrap.
    setup_start = html.index("<script", html.index("/** END COMPONENTS **/"))
    bootstrap = html[:setup_start].replace("window.innerHeight", "document.getElementById('app').clientHeight")
    bootstrap = bootstrap.replace("height: '100vh'", "height: '100%'")
    store_call = "redux.legacy_createStore(reducers,"
    if bootstrap.count(store_call) != 1:
        raise ValueError("Could not locate the Kepler store in the exported map")
    bootstrap = bootstrap.replace(store_call, "redux.legacy_createStore(withCurrentFlowPicks(reducers),")
    html = bootstrap + template.replace("__OD_METADATA__", json.dumps({
        "directory": data_dir.name, "dates": sorted(daily), "config": config,
        "zones": json.loads(zone_geojson.to_json(drop_id=True)),
    }, separators=(",", ":"))) + "\n</body></html>\n"
    html = re.sub(
        r'^\s*<link href="https://unpkg\.com/kepler\.gl@[^"]+/umd/keplergl\.min\.css" rel="stylesheet">\s*$',
        "",
        html,
        flags=re.MULTILINE,
    )
    output_path.write_text(html, encoding="utf-8", newline="\n")


def generate(trips_dir, station_path, output_path, clusters, top_n, min_trips, chunksize, profiles_path=None):
    files = check_inputs(trips_dir, station_path)

    try:
        import geopandas as gpd
        import numpy as np
        import pandas as pd
        from sklearn.cluster import KMeans
        from shapely.geometry import MultiPoint, Point
    except ImportError as error:
        raise RuntimeError(
            "Spatial map generation needs the packages in requirements.txt. "
            "Install them in a Python environment supported by those packages."
        ) from error

    stations = pd.read_csv(
        station_path,
        dtype={"station_id": "string"},
    )
    stations["station_id"] = station_key(stations["station_id"])
    stations["longitude"] = pd.to_numeric(stations["longitude"], errors="coerce")
    stations["latitude"] = pd.to_numeric(stations["latitude"], errors="coerce")
    stations = stations.dropna(subset=["station_id", "longitude", "latitude"]).drop_duplicates("station_id")
    in_dc = stations["longitude"].between(-77.3, -76.8) & stations["latitude"].between(38.7, 39.1)
    if not in_dc.all():
        raise ValueError("Station coordinates fall outside the configured Washington, D.C. bounds.")
    if len(stations) < 2:
        raise ValueError("At least two valid stations with coordinates are required.")

    station_counts = count_station_trips(files, chunksize)
    stations["parking_volume"] = stations["station_id"].map(station_counts).fillna(0).astype(int)
    missing_ids = sorted(set(station_counts) - set(stations["station_id"]))
    total_endpoints = sum(station_counts.values())
    matched_endpoints = total_endpoints - sum(station_counts[station_id] for station_id in missing_ids)
    if missing_ids:
        print(
            f"Warning: {len(missing_ids)} station IDs have no coordinates; "
            f"their trip endpoints will be excluded from spatial aggregation.",
            file=sys.stderr,
        )
    stations = stations[stations["parking_volume"] > 0].copy()
    if len(stations) < 2:
        raise ValueError("At least two stations with trips and coordinates are required.")

    station_points = gpd.GeoDataFrame(
        stations,
        geometry=gpd.points_from_xy(stations["longitude"], stations["latitude"]),
        crs="EPSG:4326",
    ).to_crs("EPSG:32618")
    xy = np.column_stack((station_points.geometry.x, station_points.geometry.y))
    cluster_count = min(clusters, len(station_points))
    model = KMeans(n_clusters=cluster_count, random_state=42, n_init=10)
    station_points["cluster_id"] = model.fit_predict(xy)
    station_to_zone = station_points.set_index("station_id")["cluster_id"].to_dict()

    zone_usage = station_points.groupby("cluster_id")["parking_volume"].sum().sort_values(ascending=False)
    top_zones = set(zone_usage.head(min(top_n, len(zone_usage))).index.astype(int))
    centers_projected = gpd.GeoSeries(
        [Point(x, y) for x, y in model.cluster_centers_],
        crs="EPSG:32618",
    ).to_crs("EPSG:4326")
    zone_records = []
    for cluster_id, group in station_points.groupby("cluster_id"):
        if int(cluster_id) not in top_zones:
            continue
        hull = MultiPoint(list(group.geometry)).convex_hull.buffer(100)
        zone_records.append(
            {
                "cluster_id": int(cluster_id),
                "parking_volume": int(zone_usage.loc[cluster_id]),
                "geometry": hull,
            }
        )
    zones = gpd.GeoDataFrame(zone_records, crs="EPSG:32618").to_crs("EPSG:4326")
    center_frame = pd.DataFrame(
        {
            "cluster_id": range(cluster_count),
            "center_lng": centers_projected.x,
            "center_lat": centers_projected.y,
        }
    )
    flows, peaks, daily = aggregate_trips(files, station_to_zone, top_zones, chunksize, min_trips)
    profiles = build_profiles(station_points, center_frame, peaks)
    zones = zones.merge(profiles, on="cluster_id", validate="one_to_one")
    build_kepler_map(zones, flows, output_path, daily)
    if profiles_path is None:
        profiles_path = output_path.with_name("zone_profiles.csv")
    profiles_path.parent.mkdir(parents=True, exist_ok=True)
    profiles.to_csv(profiles_path, index=False)
    coverage = matched_endpoints / total_endpoints if total_endpoints else 0
    return len(stations), len(top_zones), len(flows), output_path.stat().st_size, coverage, len(missing_ids)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trips-dir", type=Path, default=ROOT / "2012-capitalbikeshare-tripdata")
    parser.add_argument("--stations", type=Path, default=ROOT / "data" / "station_coordinates.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "kepler_od_map.html")
    parser.add_argument("--profiles", type=Path, help="Defaults to zone_profiles.csv beside the map")
    parser.add_argument("--clusters", type=int, default=150)
    parser.add_argument("--top-zones", type=int, default=110)
    parser.add_argument("--min-trips", type=int, default=2)
    parser.add_argument("--chunksize", type=int, default=50000)
    args = parser.parse_args()
    if args.clusters < 2 or args.top_zones < 2 or args.min_trips < 1 or args.chunksize < 1:
        parser.error("--clusters/top-zones must be >= 2; --min-trips/chunksize must be >= 1")
    try:
        station_count, zone_count, flow_count, size, coverage, missing_count = generate(
            args.trips_dir,
            args.stations,
            args.output,
            args.clusters,
            args.top_zones,
            args.min_trips,
            args.chunksize,
            args.profiles,
        )
    except (ValueError, RuntimeError) as error:
        print(f"OD map generation failed: {error}", file=sys.stderr)
        return 1
    print(
        f"Exported {args.output}: {station_count} stations, {zone_count} zones, "
        f"{flow_count} aggregated OD-hour flows, {size / 1024 / 1024:.1f} MiB; "
        f"endpoint coordinate coverage {coverage:.2%} ({missing_count} unresolved station IDs)."
    )
    if size > 30 * 1024 * 1024:
        print("Warning: map exceeds 30 MiB; review and reduce data before publishing.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
