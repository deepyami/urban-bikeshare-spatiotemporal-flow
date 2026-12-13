# Urban Bikeshare Spatiotemporal Flow —— Urban Mobility Analytics: Spatiotemporal Clustering & Demand Forecasting for Bike-Sharing Systems

End-to-end supervised learning with time-series validation, plus unsupervised zone profiling for operational insight.

[English](README.md) | [简体中文](README.zh-CN.md)

## Research questions

1. When does rental demand peak on working and non-working days?
2. How does daily demand vary by weather category, and which days warrant closer inspection?
3. Which Capital Bikeshare zones need bikes before peak hours, and which need empty docks?
4. **How accurately can hourly demand be predicted from temporal and weather features, and which factors contribute most to prediction error?**

## Data-science snapshot

**The random forest predicted next-hour demand with a mean absolute error of 33.99 rentals per hour**, compared with 96.61 for the historical weekday/hour mean. Four expanding quarterly folds (`TimeSeriesSplit`) covered the same 8,684 hours in 2012 for all three models. The other 50 observed hours lacked a 1-hour or 24-hour demand lag. [Executed forecasting section](notebooks/01_spatiotemporal_mining.ipynb#Next-hour-demand-forecasting) · [Live dashboard](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/#forecast) · [Fold scores](docs/next_hour_forecast.json)

| Next-hour demand model | MAE (rentals/hour) | RMSE (rentals/hour) |
| --- | ---: | ---: |
| Baseline (historical weekday/hour mean) | 96.61 | 140.84 |
| Ridge regression | 51.41 | 76.38 |
| **Random forest** | **33.99** | **58.30** |

| Evidence | Observed result |
| --- | --- |
| Top predictors for the random forest | Shuffling the previous hour’s rentals increased validation RMSE by 194.33 rentals/hour, followed by hour of day (+56.90) and rentals 24 hours earlier (+40.30). |
| **K-Means zone profiles** | **50 zones** lost bikes in the morning peak and gained them in the evening. **25 zones** showed the reverse pattern. [All 150 profiles](docs/zone_profiles.csv) |
| UCI hourly/daily records | 3,292,679 rides across 2011-01-01 to 2012-12-31 |
| UCI hourly demand profile | Working days peak around 08:00, 17:00, and 18:00; non-working days around 12:00-14:00 |
| 2012 Capital Bikeshare records | 2,028,911 trips; 191 historical station IDs |
| Spatial coordinate coverage | 100% of trip endpoints matched in the supplied files: 185 station-ID matches, 1 unique exact-name match, and 5 geocoded fallbacks |
| Interactive OD map | Select any of the 366 departure dates in 2012 and play its 24 local hours across the 110 busiest zones. The annual view contains 97,503 origin–destination–hour records. |

![Dashboard preview](assets/newdemo_review.png)

## Analysis design

### Predictive modeling

**Target and forecast time.** UCI’s `hour.csv` contains 17,379 observed hours in 2011–2012. At the end of each completed hour, predict total system rentals (`cnt`) for the next hour. Casual and registered rentals in the target hour sum to the outcome, so both are excluded from the inputs.

| When available | Model inputs |
| --- | --- |
| Calendar known for the target hour | Hour of day (`hr`), weekday (`weekday`, Sunday = 0), working day (`workingday`, Monday–Friday excluding holidays), holiday (`holiday`), season (`season`) |
| End of the previous hour | Observed rentals (`cnt_lag_1h`), normalized temperature (`temp_lag_1h`), weather class (`weathersit_lag_1h`) |
| Exactly 24 hours before the target | Observed rentals at the same hour yesterday (`cnt_lag_24h`) |

Unique timestamps combine date and hour. Matching on the exact timestamp preserves gaps in the hourly series. Hours missing a required lag are excluded from model fitting and from the common evaluation sample for all three methods.

**Three forecasting methods**

- **Historical mean** uses all known training counts for the same weekday and hour. An unseen combination falls back to that hour’s training mean, then to the overall training mean.
- **Ridge regression** fits one-hot encodings for calendar and weather categories and standardizes temperature and both demand lags inside each training fold. It uses `alpha=1`, the `lsqr` solver, and clips negative predictions to zero.
- **Random forest regression** takes the nine numerically coded features directly, using 120 trees, a minimum of four observations per leaf, and random seed 42. The settings are fixed across folds.

**Quarterly backtest.** `TimeSeriesSplit(n_splits=4, test_size=1)` splits calendar quarters, starting with 2011 as training history. Models and preprocessing are refitted at each quarter boundary. Within a quarter, each forecast uses the latest completed hourly observation. The training counts below cover rows with complete features. Each model column gives **MAE / RMSE** in rentals per hour. The snapshot pools predictions across all validation hours.

| Validation quarter | Train through | Training hours | Scored / observed hours | Historical mean | Ridge | Random forest |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 2012Q1 | 2011-12-31 | 8,474 | 2,161 / 2,176 | 56.83 / 92.82 | 40.24 / 60.75 | 28.28 / 50.70 |
| 2012Q2 | 2012-03-31 | 10,635 | 2,178 / 2,182 | 122.77 / 164.98 | 54.85 / 79.71 | 44.33 / 72.17 |
| 2012Q3 | 2012-06-30 | 12,813 | 2,208 / 2,208 | 126.62 / 169.78 | 60.52 / 87.03 | 36.08 / 60.84 |
| 2012Q4 | 2012-09-30 | 15,021 | 2,137 / 2,168 | 79.16 / 119.86 | 49.78 / 75.33 | 27.07 / 45.57 |

The forest had the lowest MAE and RMSE in every quarter, reducing pooled RMSE by 58.6% against the baseline. Its largest average miss was in Q2 (MAE 44.33) and its smallest in Q4 (27.07). MAE measures the average absolute miss per hour. RMSE gives greater weight to large misses.

**Feature importance.** Within each held-out quarter, one feature at a time is shuffled five times. The table gives the increase in RMSE averaged over repeats and quarters. It measures the fitted forest’s reliance on each input. Correlated inputs can share predictive information.

| Feature | Mean increase in validation RMSE (rentals/hour) |
| --- | ---: |
| Rentals 1 hour earlier (`cnt_lag_1h`) | 194.3296 |
| Target hour of day (`hr`) | 56.9006 |
| Rentals 24 hours earlier (`cnt_lag_24h`) | 40.3040 |
| Working-day flag (`workingday`) | 10.3965 |
| Day of week (`weekday`) | 3.8078 |
| Last completed hour’s temperature (`temp_lag_1h`) | 0.6703 |
| Last completed hour’s weather class (`weathersit_lag_1h`) | 0.6139 |
| Season (`season`) | 0.0035 |
| Holiday flag (`holiday`) | 0.0018 |

The most recent count provides the strongest short-term signal. Hour of day and yesterday’s same-hour count capture recurring patterns. Working-day status and temperature add less once that demand history is available. The figure and the dashboard use the same backtest. [Forecast script](code3_modeling.py) · [Full evaluation](docs/next_hour_forecast.json)

![Random forest feature importance for next-hour demand](docs/next_hour_importance.png)

### Temporal demand and weather

The hourly data and the 731 daily observations span the same period, with 2,672,662 registered and 620,017 casual rentals. Grouping by working-day flag and hour, the three busiest working-day hours were 17:00 (525.3 rentals/hour), 18:00 (492.2) and 08:00 (477.0). On non-working days, including weekends and holidays, the peaks clustered around midday at 13:00 (372.7), 12:00 (366.3) and 14:00 (364.6).

| Daily weather class (higher = more adverse) | Mean casual rentals/day | Mean registered rentals/day | Mean total rentals/day |
| --- | ---: | ---: | ---: |
| 1 | 964.0 | 3,912.8 | 4,876.8 |
| 2 | 687.4 | 3,348.5 | 4,035.9 |
| 3 | 185.5 | 1,617.8 | 1,803.3 |

The daily anomaly screen uses the median of the preceding seven complete days and their median absolute deviation (MAD). It flags a day when its absolute departure from that median exceeds `max(3 × 1.4826 × MAD, 0.35 × median, 100)`. It flagged 45 days. The largest departure was on 2012-10-29, with 22 rentals against a prior median of 7,444. Attributing the drop to a specific event would require independent evidence. [Dashboard time-series metrics](docs/uci_metrics.json)

### Spatial station and OD analysis

The four quarterly 2012 trip files identify stations by ID and name. `code1.py` matches historical stations to the supplied GBFS station feed by ID, then by unique exact name. `code2.py` provides a confidence-filtered ArcGIS fallback for the remaining names. The local audit records each match method and confidence.

`scripts/generate_od_map.py` projects station locations to EPSG:32618 and applies K-Means (150 clusters by default). The map counts trips between the 110 busiest zones by Washington, D.C. departure date and clock hour. Choose a date, drag the hour slider or press play to see all 24 hours. Zero-trip hours show zero arcs. Daily views include single trips. The annual view sums each route by hour across the year and retains totals of at least two. Serve the HTML alongside `kepler_od_map_data/` over HTTP. The map loads the selected month on demand.

The notebook inspects the four trip file headers and checks the lookup for `station_id`, `longitude` and `latitude`. It projects coordinates from EPSG:4326 to UTM zone 18N in meters. The table reproduces its K-Means comparison on 191 matched stations, with ten initializations and random seed 42 for each candidate. Inertia sums squared distances to cluster centers. The silhouette score measures how well a station fits its cluster relative to its nearest neighboring cluster.

| Clusters | Inertia (million m²) | Mean silhouette |
| ---: | ---: | ---: |
| 25 | 89.869 | 0.426 |
| 50 | 32.636 | 0.368 |
| 75 | 14.632 | 0.325 |
| 100 | 6.254 | 0.312 |
| 110 | 4.690 | 0.294 |
| 150 | 1.154 | 0.160 |

Of the six candidates, 25 clusters had the highest silhouette (0.426). The map uses 150 clusters for finer local flow detail, with a silhouette of 0.160. The exporter reads trips in chunks and counts cross-zone flows by departure hour, applying the zone and volume filters above.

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

The forecasting section runs independently from the repository root or `notebooks/` with only `hour.csv`. Its outputs show example lagged rows, fold boundaries, error metrics, and the importance chart. Running `python code3_modeling.py --next-calendar 1 1` also refits the forest on all eligible historical hours. With UCI season 1 and holiday flag 1, the point forecast for the first hour after the series (2013-01-01 00:00) is **41.20 rentals**. The observed outcome falls outside the dataset’s coverage.

The script writes the comparison and importance chart to `docs/`. To preview them locally, run `python -m http.server 8000 --directory docs` and open [the dashboard](http://localhost:8000/#forecast). The earlier calendar-and-weather comparison is available in [its evaluation report](docs/demand_forecast.json).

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
code3_modeling.py                 Historical baseline → Ridge/forest comparison → permutation importance
docs/
  index.html                     GitHub Pages dashboard
  uci_metrics.json               Derived UCI metrics
  next_hour_forecast.json        Next-hour model scores and feature ranking
  next_hour_importance.png       Held-out permutation importance for the random forest
  demand_forecast.json           Pooled and per-quarter errors, feature importance
  zone_profiles.csv              Weekday peak counts and profiles for all zones
  kepler_od_map.html             Aggregated interactive OD map
  research_project_design_en.*   English project design report (HTML/PDF)
notebooks/
  01_spatiotemporal_mining.ipynb EDA, clustering assessment, demand forecasting with baseline comparison and feature importance, and OD workflow
scripts/
  forecast_demand.py             Chronological backtest and future-hour predictions
  generate_od_map.py             Spatial aggregation, zone profiles, and map export
  generate_uci_metrics.py        Temporal metrics export
requirements.txt
```

## Data citation

UCI Bike Sharing Dataset: Hadi Fanaee-T and Joao Gama, “Event labeling combining ensemble detectors and background knowledge,” *Progress in Artificial Intelligence* (2013), [https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3). Cite the dataset paper when using or publishing results.

Capital Bikeshare trip data is provided for research and analysis; retain the source attribution and terms supplied with the original data download. Station coordinates are sourced from the supplied GBFS station information, with a limited geocoding fallback as documented above.
