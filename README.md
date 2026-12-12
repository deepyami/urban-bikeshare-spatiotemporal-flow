# Urban Bikeshare Spatiotemporal Flow

[English](README.md) | [简体中文](README.zh-CN.md)

How accurately can we forecast system-wide hourly rides? Where do riders need bikes or empty docks at peak times? The UCI hourly series answers the first question. Capital Bikeshare trip endpoints answer the second.

## Data-science snapshot

| Next-hour system demand | RMSE | MAE |
| --- | ---: | ---: |
| Historical mean for the same weekday and hour | 140.84 | 96.61 |
| Ridge regression | 76.38 | 51.41 |
| **Random forest** | **58.30** | **33.99** |

The forest reduced RMSE by **58.6%** against the historical same-slot mean over 8,684 one-hour-ahead predictions in 2012. Shuffling the previous hour’s rentals raised held-out RMSE most (+194.33 rides/hour), followed by hour of day (+56.90) and yesterday’s same-hour rentals (+40.30). [Live forecast dashboard](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/#forecast) · [Fold scores](docs/next_hour_forecast.json)

| Spatial and temporal evidence | Observed result |
| --- | --- |
| **K-Means zone profiles** | **50 zones** lost bikes in the morning peak and gained them in the evening. **25 zones** showed the reverse pattern. [All 150 profiles](docs/zone_profiles.csv) |
| UCI hourly/daily records | 3,292,679 rides across 2011-01-01 to 2012-12-31 |
| UCI hourly demand profile | Working days peak around 08:00, 17:00, and 18:00; non-working days around 12:00-14:00 |
| 2012 Capital Bikeshare records | 2,028,911 trips; 191 historical station IDs |
| Spatial coordinate coverage | 100% of trip endpoints matched in the supplied files: 185 station-ID matches, 1 unique exact-name match, and 5 geocoded fallbacks |
| Interactive OD export | 110 frequent zones and 97,503 aggregated origin-destination-hour records; approximately 7 MiB HTML |

![Dashboard preview](assets/demo_preview.png)

## Analysis design

### What predicts hourly demand?

At the end of each completed hour, predict system-wide rentals (`cnt`) for the next hour. The target hour supplies its calendar (hour, weekday, holiday, working day, season). Observed inputs are the last completed hour’s rentals, weather class and temperature, plus rentals exactly 24 hours before the target. Timestamp joins preserve gaps in the UCI series.

`TimeSeriesSplit` splits ordered calendar quarters into four expanding training windows. The first fit uses 2011. Each model is fixed for the next quarter, but each hourly prediction can use newly observed demand. Of 8,734 observed validation hours, 50 lacked an exact lag. All three methods are scored on the same remaining hours. The baseline uses training-window weekday/hour means. Ridge fits one-hot categories and scaled numeric features inside each fold. The forest uses 120 trees and at least four observations per leaf.

The forest had the lowest RMSE in every quarter. Recent demand indicates how busy the system already is, while hour of day and yesterday’s count capture recurring demand patterns. The chart shows the average held-out RMSE increase across five shuffles per feature in each quarter. Correlated predictors can share importance.

![Random forest feature importance for next-hour demand](docs/next_hour_importance.png)

### Temporal demand and weather

`bike+sharing+dataset/hour.csv` and `day.csv` provide hourly and daily UCI observations. The metrics exporter computes working/non-working hourly means, mean daily rides by weather category, overall rider totals, and daily values used by the dashboard's anomaly screen. A rolling-median/MAD screen marks unusual values for inspection; it does not label confirmed external events.

### Spatial station and OD analysis

The four quarterly 2012 trip files identify stations by ID and name. `code1.py` matches historical stations to the supplied GBFS station feed by ID, then by unique exact name. `code2.py` provides a confidence-filtered ArcGIS fallback for the remaining names. The local audit records each match method and confidence.

`scripts/generate_od_map.py` projects station locations to EPSG:32618, applies K-Means clustering (150 clusters by default), retains the 110 busiest zones, and aggregates trips by origin zone, destination zone, and hour. Flows with fewer than two trips are omitted. The resulting compact dataset powers a Kepler.gl map with zone polygons, 3D arcs, and a 24-hour timeline.

### Where would rebalancing help?

All 150 clusters receive a profile before the map’s top-zone and minimum-flow filters. For Monday through Friday, count pickups at the start time and returns at the end time, including within-zone trips. For each peak (07:00–09:59 and 16:00–18:59 local time), net share is (returns − pickups) / (returns + pickups). Shares of +20% or more indicate inflow, −20% or lower indicate outflow, and intermediate shares are labeled balanced. Fewer than 30 endpoints in a peak earns a low-sample label. These cutoffs are descriptive choices.

| Weekday pattern | Evidence from 2012 | Dispatch implication |
| --- | --- | --- |
| AM outflow / PM inflow (50 zones) | Zone 32 recorded 9,756 morning pickups and 1,633 returns. | Stock bikes before the morning peak and free docks before the evening peak. |
| AM inflow / PM outflow (25 zones) | Zone 24 recorded 21,482 morning returns and 4,527 pickups. Evening pickups exceeded returns by 12,753. | Reserve morning dock space and check bike availability before the evening peak. |
| Balanced in both peaks (17 zones) | Both peak net shares fall within ±20%. | Check live inventory before scheduling a transfer. High turnover can still empty a station within a peak. |

The other 58 zones have mixed or low-sample profiles. Use endpoint volumes alongside shares to prioritize candidate stops. Sizing a transfer requires station capacity and current inventory. [Counts, shares, station IDs, and centroids for every zone](docs/zone_profiles.csv)

### Two-source architecture

| Source | Analytical role | Output |
| --- | --- | --- |
| UCI Bike Sharing Dataset | System-wide hourly forecasting and daily summaries | Forecast evaluation and dashboard metrics |
| Capital Bikeshare 2012 trips + station coordinates | Zone peak profiles and hourly OD counts | Profile table and Kepler.gl map |

The UCI aggregates cannot be reliably joined to individual Capital Bikeshare trips; comparisons between the workstreams should be interpreted as complementary descriptions, not linked observations.

## Dashboard and project design note

- **Dashboard:** [`docs/index.html`](docs/index.html) combines temporal charts with the interactive spatial map.
- **Research design overview (English):** [PDF](docs/research_project_design_en.pdf) · [HTML source](docs/research_project_design_en.html)
- The standalone [`docs/kepler_od_map.html`](docs/kepler_od_map.html) is the map export; [`docs/uci_metrics.json`](docs/uci_metrics.json) contains derived temporal metrics.
- The dashboard uses ECharts from a CDN and therefore needs an internet connection to render its charts.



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

4. Generate the forecast evaluation, temporal metrics, map, and zone profiles.

   ```powershell
   python code3_modeling.py
   python scripts\generate_uci_metrics.py
   python scripts\generate_od_map.py --stations data\station_coordinates.csv
   ```

Run `python code3_modeling.py --next-calendar 1 1` on the original UCI file to also predict 00:00 on 1 January 2013 (season 1, public holiday). The script writes the comparison and importance chart to `docs/`. To preview them locally, run `python -m http.server 8000 --directory docs` and open [the dashboard](http://localhost:8000/#forecast). The earlier calendar-and-weather comparison is available in [its evaluation report](docs/demand_forecast.json).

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
  demand_forecast.json           Pooled and per-quarter errors, feature importance
  zone_profiles.csv              Weekday peak counts and profiles for all zones
  kepler_od_map.html             Aggregated interactive OD map
  research_project_design_en.*   English project design report (HTML/PDF)
notebooks/
  01_spatiotemporal_mining.ipynb EDA, clustering assessment, and OD workflow
scripts/
  forecast_demand.py             Chronological backtest and future-hour predictions
  generate_od_map.py             Spatial aggregation, zone profiles, and map export
  generate_uci_metrics.py        Temporal metrics export
requirements.txt
```

## Data citation

UCI Bike Sharing Dataset: Hadi Fanaee-T and Joao Gama, “Event labeling combining ensemble detectors and background knowledge,” *Progress in Artificial Intelligence* (2013), [https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3). Cite the dataset paper when using or publishing results.

Capital Bikeshare trip data is provided for research and analysis; retain the source attribution and terms supplied with the original data download. Station coordinates are sourced from the supplied GBFS station information, with a limited geocoding fallback as documented above.
