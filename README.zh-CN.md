# 城市共享单车时空流分析

[English](README.md) | [简体中文](README.zh-CN.md)

全系统每小时的骑行量能预测多准？早晚高峰，哪些区域该提前补车，哪些该留出空桩？第一个问题用 UCI 小时需求序列做回测，第二个问题用 Capital Bikeshare 逐笔取还车记录分析。

## 数据分析速览

| 小时需求预测 | RMSE | MAE |
| --- | ---: | ---: |
| 历史同期均值（同星期几、同小时） | 140.63 | 96.32 |
| Ridge 回归 | 149.08 | 101.71 |
| **随机森林** | **118.68** | **83.66** |

按时间顺序逐季验证，合并 2012 年四个季度共 8,734 个验证小时计算误差，单位为次骑行/小时。随机森林比历史均值基线降低了 **15.6%** 的 RMSE。打乱**小时**后，验证 RMSE 的增幅最大（+120.93），其次为工作日标记（+31.03）和温度（+20.90）。[逐折误差与特征排名](docs/demand_forecast.json)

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

预测目标是 UCI 全系统每小时的骑行总量 `cnt`。两个回归模型使用小时、星期几、工作日标记、季节、天气等级和归一化温度。基线取训练期内同星期几、同小时的平均骑行量。Ridge 对日历与天气类别做独热编码，对温度做标准化，预测值最低取零。随机森林使用 120 棵树，每个叶节点至少包含 4 条观测。各折均采用相同的模型设置。

第一折用 2011 年数据训练，预测 2012 年第一季度。此后每折把刚结束的季度纳入训练，再预测下一季度有观测的小时。每个训练窗口独立计算基线、拟合预处理步骤。输入排除了相加等于目标值的 `casual` 和 `registered`。回测使用当小时观测到的天气和温度，实际提前预测需要按 UCI 口径编码的天气预报，误差也会受到预报准确度的影响。

第一季度，历史均值比随机森林更准（RMSE 92.51 对 110.92），其余三个季度随机森林均最优。小时排在首位，说明模型依赖日内骑行节奏，包括工作日与非工作日高峰时段的变化。重要性取自逐折验证集，每次打乱一个特征，计算 RMSE 增幅，再对五次置换、四个季度取平均。相关的日历变量可能分享一部分预测信息。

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
   python scripts\forecast_demand.py
   python scripts\generate_uci_metrics.py
   python scripts\generate_od_map.py --stations data\station_coordinates.csv
   ```

单独运行预测脚本只需要 `hour.csv`。要预测新时段，可向该脚本传入 `--future data/future_hours.csv --predictions data/predictions.csv`。输入每行对应一个晚于训练期的小时，须按 UCI 口径提供 `dteday,hr,weekday,workingday,season,weathersit,temp`。脚本用全部历史数据重新拟合随机森林，按时间戳输出预期骑行量。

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
