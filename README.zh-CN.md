# 城市共享单车时空流分析 —— 共享单车系统的时空聚类与需求预测

[English](README.md) | [简体中文](README.zh-CN.md)

## 研究问题

1. 工作日和非工作日分别在几点出现租借高峰？
2. 日租借量如何随天气等级变化，哪些日期值得进一步检查？
3. 在 Capital Bikeshare 的早晚高峰到来前，哪些区域需要补车，哪些区域需要预留空桩？
4. **利用时间和天气特征，能多准确地预测下一小时的租借量？哪些特征对预测误差的影响最大？**

## 数据分析速览

**随机森林预测下一小时租借量的平均绝对误差为 33.99 次/小时**，历史同期均值基线为 96.61 次/小时。三个模型均用 `TimeSeriesSplit` 逐季扩展训练窗口，在 2012 年相同的 8,684 个小时上完成四折验证。其余 50 个有观测的小时缺少前 1 小时或前 24 小时的租借量。[已运行的 Notebook 建模章节](notebooks/01_spatiotemporal_mining.ipynb#Next-hour-demand-forecasting) · [在线仪表盘](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/#forecast) · [逐折误差](docs/next_hour_forecast.json)

| 下一小时需求预测模型 | MAE（次/小时） | RMSE（次/小时） |
| --- | ---: | ---: |
| 基线（同星期几、同小时的历史均值） | 96.61 | 140.84 |
| Ridge 回归 | 51.41 | 76.38 |
| **随机森林** | **33.99** | **58.30** |

| 分析项目 | 观测结果 |
| --- | --- |
| 随机森林最重要的特征 | 打乱上一小时租借量后，验证 RMSE 增加 194.33 次/小时，其次是预测时段是几点（+56.90）和昨日同小时租借量（+40.30）。 |
| **K-Means 区域画像** | **50 个区域**早高峰净流出、晚高峰净流入，**25 个区域**方向相反。[全部 150 个区域的画像](docs/zone_profiles.csv) |
| UCI 小时/日数据 | 2011-01-01 至 2012-12-31 共 3,292,679 次骑行 |
| UCI 小时需求特征 | 工作日高峰约在 08:00、17:00、18:00；非工作日高峰集中于 12:00-14:00 |
| 2012 年 Capital Bikeshare 订单 | 2,028,911 笔订单，涉及 191 个历史站点编号 |
| 空间坐标覆盖率 | 当前提供的数据中，订单端点坐标匹配率为 100%：185 个站点编号匹配、1 个唯一精确站名匹配、5 个地理编码兜底 |
| 交互式 OD 地图 | 110 个高频区域、97,503 条按起点-终点-小时聚合的记录；HTML 约 7 MiB |

![仪表盘预览](assets/demo_preview.png)

## 分析设计

### 预测建模

预测下一小时租借量（`cnt`）时，两个模型均按时间戳提取前 1 小时和前 24 小时的租借量，并使用上一小时的天气、温度及目标时段的小时、星期几等日历特征。`TimeSeriesSplit` 从 2011 年的训练数据起步，逐季扩展训练窗口，在下一季度的同一批小时上比较历史均值、Ridge 回归（日历与天气类别采用独热编码）和随机森林。下图按置换重要性排序：在每个验证季度将单个特征打乱五次，用验证 RMSE 的平均增幅衡量随机森林对该特征的依赖程度。

![随机森林下一小时需求预测的置换特征重要性](docs/next_hour_importance.png)

### 时间需求与天气

`bike+sharing+dataset/hour.csv` 和 `day.csv` 提供 UCI 小时与日级观测。指标脚本计算工作日/非工作日小时均值、不同天气等级下的日均骑行量、骑行总量，以及仪表盘异常筛查所需的日需求数据。异常筛查基于滚动中位数与 MAD 的稳健统计方法，结果仅用于提示进一步检查，不应视作已确认的外部事件。

### 站点匹配与空间 OD 分析

2012 年四个季度的订单文件包含站点编号和名称，但不含坐标。`code1.py` 首先按编号匹配所提供的 GBFS 站点信息，再尝试唯一精确站名匹配；`code2.py` 对剩余站名提供带置信度门槛的 ArcGIS 地理编码兜底。本地匹配审计会记录每个站点的匹配方式与置信度。

`scripts/generate_od_map.py` 将站点坐标投影至 EPSG:32618，执行 K-Means 聚类（默认 150 个聚类），保留骑行端点量最高的 110 个区域，并按起点区域、终点区域和小时聚合订单。少于 2 笔的流向不会纳入导出。聚合结果用于 Kepler.gl 地图，呈现区域多边形、3D 弧线和 24 小时时间轴。

### 哪些区域值得优先调度？

画像覆盖全部 150 个区域，计算发生在地图的区域和流量筛选之前。统计周一至周五的取还车端点，按实际开始时间计取车、实际结束时间计还车，计入区内骑行。早高峰取 07:00–09:59，晚高峰取 16:00–18:59，均为当地时间。每个高峰的净流入占比为（还车数 − 取车数）/（还车数 + 取车数）。占比 ≥20% 记为净流入，≤−20% 记为净流出，中间记为均衡。单个高峰累计不足 30 个端点则标记为样本不足。这些阈值用于描述历史模式。

| 周内高峰画像 | 2012 年订单证据 | 调度含义 |
| --- | --- | --- |
| 早出晚进（50 个区域） | 32 号区早高峰取车 9,756 次，还车 1,633 次。 | 早高峰前补车，晚高峰前腾出空桩。 |
| 早进晚出（25 个区域） | 24 号区早高峰还车 21,482 次、取车 4,527 次，晚高峰取车比还车多 12,753 次。 | 早高峰前预留空桩，晚高峰前检查可借车辆。 |
| 两个高峰均衡（17 个区域） | 早晚两个时段的净流入占比绝对值均低于 20%。 | 调车前先核对实时库存。即使时段总量均衡，高周转站点也可能短时缺车。 |

其余 58 个区域呈现其他早晚组合，或至少一个高峰样本不足。确定调度优先级时应结合占比和绝对流量，具体调车数量还需要站点容量与实时库存。[各区的端点计数、净流入占比、站点编号与中心坐标](docs/zone_profiles.csv)

### 双源数据架构

| 数据源 | 分析角色 | 输出 |
| --- | --- | --- |
| UCI Bike Sharing Dataset | 全系统小时需求预测与日级汇总 | 预测评估与仪表盘指标 |
| Capital Bikeshare 2012 订单 + 站点坐标 | 区域高峰画像与分时 OD 流量 | 区域画像表与 Kepler.gl 交互地图 |

UCI 汇总数据无法可靠地连接到 Capital Bikeshare 的每一笔订单；两条分析线应作为互补描述解读，而不是关联后的逐笔观测。

## 可视化与项目设计文档

- **仪表盘：** [`docs/index.html`](docs/index.html)，结合时间图表与交互空间地图。
- **全英文科研项目设计概述：** [PDF](docs/research_project_design_en.pdf) · [HTML 源文件](docs/research_project_design_en.html)
- 独立地图见 [`docs/kepler_od_map.html`](docs/kepler_od_map.html)，衍生时间指标见 [`docs/uci_metrics.json`](docs/uci_metrics.json)。
- 仪表盘通过 CDN 加载 ECharts，绘制图表需要联网。


## 复现分析

使用 Python 3.9 或更高版本。原始数据目录仅在本地使用，已配置为不纳入 Git。

```powershell
python -m pip install -r requirements.txt
```

1. 将 UCI 原始 CSV 放入 `bike+sharing+dataset/`，将 2012 年四个季度订单 CSV 放入 `2012-capitalbikeshare-tripdata/`。
2. 将提供的 GBFS 站点文件放在项目根目录，并命名为 `station_information.json`。
3. 生成本地历史站点坐标表（ArcGIS 兜底需要网络连接）：

   ```powershell
   python code1.py --geocode-missing
   ```

4. 生成需求预测评估、时间指标、空间地图与区域画像。

   ```powershell
   python code3_modeling.py
   python scripts\generate_uci_metrics.py
   python scripts\generate_od_map.py --stations data\station_coordinates.csv
   ```

使用原始 UCI 文件运行 `python code3_modeling.py --next-calendar 1 1`，还可预测 2013 年 1 月 1 日零时的需求（季节编码 1，节假日标记 1）。脚本将评估和柱状图写入 `docs/`。本地运行 `python -m http.server 8000 --directory docs` 后即可[打开仪表盘](http://localhost:8000/#forecast)。原有日历与天气模型的结果见[历史评估报告](docs/demand_forecast.json)。

## 解读边界与局限

- GBFS 描述的是当前站点名录，并不一定代表 2012 年的精确位置。5 个历史站名需要通过地理编码补齐；在作出精细空间结论前，应复核这些位置及本地匹配审计。
- K-Means 区域是分析聚合单元，并非官方街区或行政边界。聚类数、区域筛选方式和最小流量门槛都会影响呈现结果。
- 异常筛查仅提供稳健统计意义上的复核线索，不是因果模型或已验证的事件检测器。
- UCI 与 Capital Bikeshare 的观测结构不同，不应视为已合并的同一抽样数据。
- 仪表盘和嵌入地图依赖第三方网页库，加载时需要网络连接。

## 项目目录

```text
assets/                          预览图
bike+sharing+dataset/            本地 UCI 输入数据（Git 忽略）
2012-capitalbikeshare-tripdata/  本地订单输入数据（Git 忽略）
code1.py                         站点匹配与覆盖率审计
code2.py                         ArcGIS 地理编码兜底
code3_modeling.py                 历史均值基线 → Ridge 与随机森林比较 → 置换特征重要性
docs/
  index.html                     GitHub Pages 仪表盘
  uci_metrics.json               UCI 衍生指标
  next_hour_forecast.json        下一小时预测的模型误差与特征排名
  next_hour_importance.png       随机森林在验证集上的置换特征重要性
  demand_forecast.json           总体与逐季误差、特征重要性
  zone_profiles.csv              全部区域的周内高峰端点计数与画像
  kepler_od_map.html             聚合后的交互式 OD 地图
  research_project_design_en.*   全英文项目设计报告（HTML/PDF）
notebooks/
  01_spatiotemporal_mining.ipynb 探索性分析、聚类评估、需求预测（含基线比较与特征重要性）及 OD 分析
scripts/
  forecast_demand.py             时序回测与新时段需求预测
  generate_od_map.py             空间聚合、区域画像与地图导出
  generate_uci_metrics.py        时间指标导出
requirements.txt
```

## 数据引用

UCI Bike Sharing Dataset：Hadi Fanaee-T 与 Joao Gama，“Event labeling combining ensemble detectors and background knowledge”，*Progress in Artificial Intelligence*（2013），[https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3)。使用或发表相关结果时请引用该数据集论文。

Capital Bikeshare 订单数据用于研究与分析；请保留原始下载材料所附的数据来源说明及使用条款。站点坐标来自所提供的 GBFS 站点信息，少数站点使用地理编码兜底，详见上文。
