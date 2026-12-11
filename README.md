# Urban Bikeshare Spatiotemporal Flow

[English](README.md) | [简体中文](README.zh-CN.md)

> **A reproducible, data-driven study of when people ride and how trips connect urban places.**

![Dashboard preview](assets/demo_preview.png)

This project combines temporal demand analysis from the UCI Bike Sharing Dataset with spatial origin-destination (OD) analysis of 2012 Capital Bikeshare trip records. The two sources have different units and coverage, so they are analyzed in complementary workstreams rather than joined as if they were trip-level observations.

## Research questions

1. How does hourly bike demand differ between working and non-working days?
2. How is daily demand associated with the UCI weather categories, and which days merit further anomaly review?
3. Which station clusters and hour-specific OD flows stand out in the 2012 Capital Bikeshare records?

## Data-science snapshot

| Evidence | Observed result |
| --- | --- |
| UCI hourly/daily records | 3,292,679 rides across 2011-01-01 to 2012-12-31 |
| UCI hourly demand profile | Working days peak around 08:00, 17:00, and 18:00; non-working days around 12:00-14:00 |
| 2012 Capital Bikeshare records | 2,028,911 trips; 191 historical station IDs |
| Spatial coordinate coverage | 100% of trip endpoints matched in the supplied files: 185 station-ID matches, 1 unique exact-name match, and 5 geocoded fallbacks |
| Interactive OD export | 110 frequent zones and 97,503 aggregated origin-destination-hour records; approximately 7 MiB HTML |

These are descriptive results from the supplied data, not causal estimates. Coordinate coverage measures successful matching, not historical positional accuracy.

## Analysis design

### Temporal demand and weather

`bike+sharing+dataset/hour.csv` and `day.csv` provide hourly and daily UCI observations. The metrics exporter computes working/non-working hourly means, mean daily rides by weather category, overall rider totals, and daily values used by the dashboard's anomaly screen. A rolling-median/MAD screen marks unusual values for inspection; it does not label confirmed external events.

### Spatial station and OD analysis

The four quarterly 2012 trip files contain station IDs and names but no coordinates. `code1.py` matches historical stations to the supplied GBFS station feed by ID, then by unique exact name; `code2.py` provides a confidence-filtered ArcGIS fallback for the remaining station names. The local match audit records the method and confidence for each result.

`scripts/generate_od_map.py` projects station locations to EPSG:32618, applies K-Means clustering (150 clusters by default), retains the 110 busiest zones, and aggregates trips by origin zone, destination zone, and hour. Flows with fewer than two trips are omitted. The resulting compact dataset powers a Kepler.gl map with zone polygons, 3D arcs, and a 24-hour timeline.

### Two-source architecture

| Source | Analytical role | Output |
| --- | --- | --- |
| UCI Bike Sharing Dataset | Hourly/day-level temporal and weather summaries | ECharts dashboard metrics |
| Capital Bikeshare 2012 trips + station coordinates | Trip-level spatial clustering and OD flow counts | Kepler.gl interactive map |

The UCI aggregates cannot be reliably joined to individual Capital Bikeshare trips; comparisons between the workstreams should be interpreted as complementary descriptions, not linked observations.

## Dashboard and project design note

- **Dashboard:** [`docs/index.html`](docs/index.html) combines temporal charts with the interactive spatial map.
- **Research design overview (English):** [PDF](docs/research_project_design_en.pdf) · [HTML source](docs/research_project_design_en.html)
- The standalone [`docs/kepler_od_map.html`](docs/kepler_od_map.html) is the map export; [`docs/uci_metrics.json`](docs/uci_metrics.json) contains derived temporal metrics.
- The dashboard uses ECharts from a CDN and therefore needs an internet connection to render its charts.

GitHub Pages is **not yet enabled** for this repository. To publish the dashboard, open **Settings → Pages**, choose **Deploy from a branch**, then select `main` and `/docs`. The expected URL is [deepyami.github.io/urban-bikeshare-spatiotemporal-flow](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/).

## Reproduce the analysis

Use Python 3.9 or later. The raw source folders are local-only and intentionally excluded from Git.

```powershell
python -m pip install -r requirements.txt
```

1. Place the original UCI CSVs in `bike+sharing+dataset/` and the four quarterly trip CSVs in `2012-capitalbikeshare-tripdata/`.
2. Place the supplied GBFS station file at the project root as `station_information.json`.
3. Generate the local historical station-coordinate lookup (ArcGIS fallback requires network access):

   ```powershell
   python code1.py --geocode-missing
   ```

4. Regenerate the spatial map and temporal metrics:

   ```powershell
   python scripts\generate_od_map.py --stations data\station_coordinates.csv
   python scripts\generate_uci_metrics.py
   ```

The coordinate lookup and match audit are written under `data/`, which is git-ignored. The UCI exporter uses only the Python standard library; the spatial exporter uses the packages in `requirements.txt`.

## Interpretation and limitations

- The GBFS feed describes a current station inventory, not necessarily the exact 2012 station position. Five historical station names required geocoding; review those locations and the local match audit before making fine-grained claims.
- K-Means zones are analytical aggregations, not official neighborhoods or administrative boundaries. Cluster count, top-zone selection, and the two-trip flow threshold affect the displayed pattern.
- The anomaly screen is a robust statistical flag for follow-up, not a causal model or verified event detector.
- UCI and Capital Bikeshare have different observation structures and should not be treated as one joined sample.
- The dashboard and embedded map rely on third-party web libraries; a network connection is required to load them.

## Repository map

```text
assets/                          Preview image
bike+sharing+dataset/            Local UCI input (ignored by Git)
2012-capitalbikeshare-tripdata/  Local trip inputs (ignored by Git)
code1.py                         Station matching and coverage audit
code2.py                         ArcGIS fallback geocoder
docs/
  index.html                     GitHub Pages dashboard
  uci_metrics.json               Derived UCI metrics
  kepler_od_map.html             Aggregated interactive OD map
  research_project_design_en.*   English project design report (HTML/PDF)
notebooks/
  01_spatiotemporal_mining.ipynb EDA, clustering assessment, and OD workflow
scripts/
  generate_od_map.py             Spatial aggregation and map export
  generate_uci_metrics.py        Temporal metrics export
requirements.txt
```

## Data citation

UCI Bike Sharing Dataset: Hadi Fanaee-T and Joao Gama, “Event labeling combining ensemble detectors and background knowledge,” *Progress in Artificial Intelligence* (2013), [https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3). Cite the dataset paper when using or publishing results.

Capital Bikeshare trip data is provided for research and analysis; retain the source attribution and terms supplied with the original data download. Station coordinates are sourced from the supplied GBFS station information, with a limited geocoding fallback as documented above.
