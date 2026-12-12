# 城市共享单车时空流分析

[English](README.md) | [简体中文](README.zh-CN.md)

全系统每小时的骑行量能预测多准？早晚高峰，哪些区域该提前补车，哪些该留出空桩？第一个问题用 UCI 小时需求序列做回测，第二个问题用 Capital Bikeshare 逐笔取还车记录分析。

## 数据分析速览

| 下一小时全系统租借量 | RMSE | MAE |
| --- | ---: | ---: |
| 历史同期均值（同星期几、同小时） | 140.84 | 96.61 |
| Ridge 回归 | 76.38 | 51.41 |
| **随机森林** | **58.30** | **33.99** |

按时间顺序回测 2012 年的 8,684 次下一小时预测，随机森林比历史同期均值降低了 **58.6%** 的 RMSE。打乱上一小时租借量后，验证 RMSE 增幅最大（+194.33 次/小时），其次是目标小时（+56.90）和昨日同小时租借量（+40.30）。[在线预测仪表盘](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/#forecast) · [逐折误差](docs/next_hour_forecast.json)

| 时空分析 | 观测结果 |
| --- | --- |
| **K-Means 区域画像** | **50 个区域**早高峰净流出、晚高峰净流入，**25 个区域**方向相反。[全部 150 个区域的画像](docs/zone_profiles.csv) |
| UCI 小时/日数据 | 2011-01-01 至 2012-12-31 共 3,292,679 次骑行 |
| UCI 小时需求特征 | 工作日高峰约在 08:00、17:00、18:00；非工作日高峰集中于 12:00-14:00 |
| 2012 年 Capital Bikeshare 订单 | 2,028,911 笔订单，涉及 191 个历史站点编号 |
| 空间坐标覆盖率 | 当前提供的数据中，订单端点坐标匹配率为 100%：185 个站点编号匹配、1 个唯一精确站名匹配、5 个地理编码兜底 |
| 交互式 OD 地图 | 110 个高频区域、97,503 条按起点-终点-小时聚合的记录；HTML 约 7 MiB |

![仪表盘预览](assets/demo_preview.png)

## 分析设计

### 哪些特征能预测小时需求？

每个小时结束后，预测下一小时的全系统租借量 `cnt`。目标小时提供已知的日历特征（小时、星期几、节假日、工作日、季节）。需求与天气取自已完成的小时，包括上一小时的租借量、天气等级和温度，以及目标时刻往前整 24 小时的租借量。按时间戳匹配能识别 UCI 序列中的缺测。

`TimeSeriesSplit` 按有序季度生成四个扩展训练窗口，第一折使用 2011 年训练。模型在下一个季度内固定，每小时预测时更新已观测的租借量。2012 年有 8,734 个目标小时有观测，其中 50 个缺少精确滞后值，三种方法统一在其余小时上评分。基线取训练期同星期几、同小时的均值。Ridge 在各训练折内拟合独热编码与数值标准化。随机森林使用 120 棵树，每个叶节点至少有 4 个样本。

随机森林在四个季度的 RMSE 均最低。上一小时的租借量反映系统刚刚有多繁忙，目标小时和昨日同期需求则反映反复出现的日内骑行节奏。下图是在各季度验证集上逐一打乱特征、各重复五次后，RMSE 的平均增幅。相关特征可能分享一部分预测信息。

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
docs/
  index.html                     GitHub Pages 仪表盘
  uci_metrics.json               UCI 衍生指标
  demand_forecast.json           总体与逐季误差、特征重要性
  zone_profiles.csv              全部区域的周内高峰端点计数与画像
  kepler_od_map.html             聚合后的交互式 OD 地图
  research_project_design_en.*   全英文项目设计报告（HTML/PDF）
notebooks/
  01_spatiotemporal_mining.ipynb EDA、聚类评估与 OD 流程
scripts/
  forecast_demand.py             时序回测与新时段需求预测
  generate_od_map.py             空间聚合、区域画像与地图导出
  generate_uci_metrics.py        时间指标导出
requirements.txt
```

## 数据引用

UCI Bike Sharing Dataset：Hadi Fanaee-T 与 Joao Gama，“Event labeling combining ensemble detectors and background knowledge”，*Progress in Artificial Intelligence*（2013），[https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3)。使用或发表相关结果时请引用该数据集论文。

Capital Bikeshare 订单数据用于研究与分析；请保留原始下载材料所附的数据来源说明及使用条款。站点坐标来自所提供的 GBFS 站点信息，少数站点使用地理编码兜底，详见上文。
