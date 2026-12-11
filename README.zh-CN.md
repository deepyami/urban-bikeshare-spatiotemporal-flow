# 城市共享单车时空流分析

[English](README.md) | [简体中文](README.zh-CN.md)

> **以可复现的数据分析，探索人们何时骑行，以及骑行如何连接城市空间。**

![仪表盘预览](assets/demo_preview.png)

本项目将 UCI Bike Sharing Dataset 的时间需求分析，与 2012 年 Capital Bikeshare 订单的空间起讫点（OD）分析结合展示。两类数据的观测单元与覆盖范围不同，因此采用互补的分析流程，而不是将它们误当成可逐笔连接的同一数据集。

## 研究问题

1. 工作日与非工作日的小时级骑行需求有何差异？
2. 每日需求与 UCI 天气等级有何关联？哪些日期值得进一步进行异常复核？
3. 在 2012 年 Capital Bikeshare 订单中，哪些站点聚类区域与分时 OD 流更突出？

## 数据分析速览

| 数据证据 | 观测结果 |
| --- | --- |
| UCI 小时/日数据 | 2011-01-01 至 2012-12-31 共 3,292,679 次骑行 |
| UCI 小时需求特征 | 工作日高峰约在 08:00、17:00、18:00；非工作日高峰集中于 12:00-14:00 |
| 2012 年 Capital Bikeshare 订单 | 2,028,911 笔订单，涉及 191 个历史站点编号 |
| 空间坐标覆盖率 | 当前提供的数据中，订单端点坐标匹配率为 100%：185 个站点编号匹配、1 个唯一精确站名匹配、5 个地理编码兜底 |
| 交互式 OD 地图 | 110 个高频区域、97,503 条按起点-终点-小时聚合的记录；HTML 约 7 MiB |

以上是对所提供数据的描述性分析，不代表因果估计。坐标覆盖率仅表示匹配成功，不代表已验证历史坐标的准确性。

## 分析设计

### 时间需求与天气

`bike+sharing+dataset/hour.csv` 和 `day.csv` 提供 UCI 小时与日级观测。指标脚本计算工作日/非工作日小时均值、不同天气等级下的日均骑行量、骑行总量，以及仪表盘异常筛查所需的日需求数据。异常筛查基于滚动中位数与 MAD 的稳健统计方法，结果仅用于提示进一步检查，不应视作已确认的外部事件。

### 站点匹配与空间 OD 分析

2012 年四个季度的订单文件包含站点编号和名称，但不含坐标。`code1.py` 首先按编号匹配所提供的 GBFS 站点信息，再尝试唯一精确站名匹配；`code2.py` 对剩余站名提供带置信度门槛的 ArcGIS 地理编码兜底。本地匹配审计会记录每个站点的匹配方式与置信度。

`scripts/generate_od_map.py` 将站点坐标投影至 EPSG:32618，执行 K-Means 聚类（默认 150 个聚类），保留骑行端点量最高的 110 个区域，并按起点区域、终点区域和小时聚合订单。少于 2 笔的流向不会纳入导出。聚合结果用于 Kepler.gl 地图，呈现区域多边形、3D 弧线和 24 小时时间轴。

### 双源数据架构

| 数据源 | 分析角色 | 输出 |
| --- | --- | --- |
| UCI Bike Sharing Dataset | 小时/日级时间和天气汇总 | ECharts 时间特征仪表盘 |
| Capital Bikeshare 2012 订单 + 站点坐标 | 逐笔订单空间聚类与 OD 流计数 | Kepler.gl 交互地图 |

UCI 汇总数据无法可靠地连接到 Capital Bikeshare 的每一笔订单；两条分析线应作为互补描述解读，而不是关联后的逐笔观测。

## 可视化与项目设计文档

- **仪表盘：** [`docs/index.html`](docs/index.html)，结合时间图表与交互空间地图。
- **全英文科研项目设计概述：** [PDF](docs/research_project_design_en.pdf) · [HTML 源文件](docs/research_project_design_en.html)
- 独立地图见 [`docs/kepler_od_map.html`](docs/kepler_od_map.html)，衍生时间指标见 [`docs/uci_metrics.json`](docs/uci_metrics.json)。
- 仪表盘通过 CDN 加载 ECharts，绘制图表需要联网。

该仓库的 GitHub Pages **尚未启用**。如需发布，请进入仓库 **Settings → Pages**，选择 **Deploy from a branch**，然后选择 `main` 分支和 `/docs` 目录。预期网址为 [deepyami.github.io/urban-bikeshare-spatiotemporal-flow](https://deepyami.github.io/urban-bikeshare-spatiotemporal-flow/)。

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

4. 重新生成空间地图和时间指标：

   ```powershell
   python scripts\generate_od_map.py --stations data\station_coordinates.csv
   python scripts\generate_uci_metrics.py
   ```

坐标表与匹配审计写入 `data/`，该目录已被 `.gitignore` 忽略。UCI 指标导出脚本只使用 Python 标准库；空间导出脚本使用 `requirements.txt` 中的依赖。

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
  kepler_od_map.html             聚合后的交互式 OD 地图
  research_project_design_en.*   全英文项目设计报告（HTML/PDF）
notebooks/
  01_spatiotemporal_mining.ipynb EDA、聚类评估与 OD 流程
scripts/
  generate_od_map.py             空间聚合与地图导出
  generate_uci_metrics.py        时间指标导出
requirements.txt
```

## 数据引用

UCI Bike Sharing Dataset：Hadi Fanaee-T 与 Joao Gama，“Event labeling combining ensemble detectors and background knowledge”，*Progress in Artificial Intelligence*（2013），[https://doi.org/10.1007/s13748-013-0040-3](https://doi.org/10.1007/s13748-013-0040-3)。使用或发表相关结果时请引用该数据集论文。

Capital Bikeshare 订单数据用于研究与分析；请保留原始下载材料所附的数据来源说明及使用条款。站点坐标来自所提供的 GBFS 站点信息，少数站点使用地理编码兜底，详见上文。
