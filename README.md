# Urban Bikeshare Spatiotemporal Flow

> **GitHub Pages (expected URL; active after publishing):** [deepyami.github.io/urban-bikeshare-spatiotemporal-flow](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/)

![Dashboard preview](assets/demo_preview.png)

An interactive, dark-mode dashboard for exploring Washington, D.C. bike-sharing demand through two complementary datasets:

- **UCI Bike Sharing Dataset** — hourly and daily ride counts, weather, and calendar attributes power the temporal charts and daily anomaly screening.
- **2012 Capital Bikeshare trip records** — individual station-to-station trips drive the spatial clustering and OD flow map. The trip CSVs have station IDs/names but no coordinates; the official GBFS station file supplies current coordinates, with a small ArcGIS fallback for retired stations.

The sources are analyzed side by side, not joined row by row. The UCI data is an aggregation and cannot be reliably matched to each Capital Bikeshare trip.

## Dashboard

The GitHub Pages site is served from [`docs/`](./docs/). It loads the generated [`uci_metrics.json`](./docs/uci_metrics.json) and presents:

- Daily ride totals and casual/registered rider totals.
- The observed 24-hour average demand profiles for working and non-working days.
- Mean daily rides by UCI weather category.
- Daily demand with a rolling-median baseline and robust statistical anomaly flags.
- An interactive Kepler.gl map with 110 frequent zones, 3D OD arcs, and a 24-hour timeline.

The anomaly flags are exploratory screening signals, not verified event labels. Charts are rendered with ECharts from a CDN, so the hosted page needs an internet connection.

## Regenerate temporal metrics

From the project directory, with Python 3.9 or later:

```powershell
python scripts\generate_uci_metrics.py
```

The script reads `bike+sharing+dataset/hour.csv` and `day.csv`, then writes `docs/uci_metrics.json`. It uses only Python's standard library. Optional `--hour`, `--day`, and `--output` arguments can point to alternate files.

## Spatial OD workflow

The four 2012 quarterly CSVs in `2012-capitalbikeshare-tripdata/` are excluded from Git. Their schema includes trip duration, start/end timestamps, station IDs/names, bike number, and member type; it does **not** include coordinates. The provided official GBFS `station_information.json` contains `short_name` station numbers and coordinates. Run the station match first:

```powershell
python code1.py --geocode-missing
```

The matcher first joins on the five-digit station number, then permits only unique exact-name matches, and uses the ArcGIS fallback for remaining historical names. It writes the local lookup to `data/station_coordinates.csv` plus a match audit; neither file is included in Git. Geocoding requires network access and records only high-confidence results inside the Washington, D.C. service area.

On the supplied files, the GBFS ID/name join matched 186 of 191 historical stations (93.69% of trip endpoints). ArcGIS geocoding resolved the remaining five names, bringing the endpoint match rate to 100%; the audit records the five geocoded locations and scores. These figures can change if the source station feed or trip files are updated.

Then generate the OD map:

```powershell
python scripts\generate_od_map.py --stations data\station_coordinates.csv
```

The exporter processes trips in chunks, reports coordinate coverage, clusters station locations, selects frequent zones, aggregates by origin/destination/hour, and writes the interactive map to `docs/kepler_od_map.html`. Review the generated HTML size before publishing it.

GBFS coordinates describe the current station inventory, so historical sites may have moved. The match audit distinguishes ID, exact-name, and geocoded matches; review geocoded and renamed stations before interpreting fine-grained spatial results.

## Project layout

```text
assets/                          # Project artwork and preview images
bike+sharing+dataset/            # Local UCI source data (CSV files ignored by Git)
station_information.json         # Official GBFS station metadata
code1.py                         # Historical station ID/name matching and audit
code2.py                         # ArcGIS fallback for unmatched station names
docs/
  index.html                     # GitHub Pages dashboard
  uci_metrics.json               # Derived UCI metrics, safe to publish
2012-capitalbikeshare-tripdata/  # Local raw trip records (ignored by Git)
scripts/
  generate_uci_metrics.py        # UCI metrics exporter
  generate_od_map.py             # Cluster, aggregate, and export the OD map
notebooks/
  01_spatiotemporal_mining.ipynb # Analysis notebook
requirements.txt
```

## Data citation

UCI Bike Sharing Dataset: Hadi Fanaee-T and Joao Gama, “Event labeling combining ensemble detectors and background knowledge,” *Progress in Artificial Intelligence* (2013), DOI: [10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3). Cite the dataset paper when using or publishing results.

Capital Bikeshare trip data is provided for research and analysis; retain the source attribution and terms supplied with the original data download.
