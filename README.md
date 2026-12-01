# 基于 ETL 的 Steam 游戏市场数据分析与推荐系统

Python 数据分析课程项目：**requests 采集 → pandas 清洗 → PyMySQL 入仓 → MySQL 8.0 星型数仓 → pandas / Matplotlib / Seaborn 分析 → Flask 5000 展示**。

> **当前数据口径**：`fact_review` 共 **952,042** 条，全部 `data_origin='crawled'`，不使用模板扩样。仓库只保留代码、文档、图表和小体量清洗结果，不含 418 MB 的 `reviews.csv` 和约 428 MB 的原始 JSON；完整数据通过整库包 `steam_dw_share.sql` 交付。
>
> **本版本说明**：只保留 Python 数据分析链路和 Flask 5000 展示端。

## 一、项目能力

- **数据采集**：调用 Steam 公开接口抓取游戏目录、区域榜单和评论，原始数据落盘为 JSON/JSONL。
- **数据清洗**：用 pandas 完成字段类型转换、缺失值处理、去重、日期解析、异常值裁剪和维度/桥接表生成。
- **数据入仓**：用 PyMySQL 将清洗结果写入 MySQL 星型数仓，单事务提交，失败回滚，并记录 ETL 日志。
- **数据分析**：用 pandas 做品类、标签、价格、折扣、评论趋势、语言分布等聚合分析。
- **数据可视化**：用 Matplotlib 和 Seaborn 生成 14 张图表，输出到 `data/charts/`。
- **Web 展示**：用 Flask + Jinja2 + Chart.js 提供首页、游戏库、区域榜单、市场分析、个性化推荐等页面。
- **个性化推荐**：按游戏品类和标签权重计算相似度，返回同品类/同标签的推荐结果。

## 二、数据快照

- 去重游戏 **86** 款。
- 区域榜单 **148** 条：CN 50 条、HK 50 条、GLOBAL 48 条。
- 品类桥接 **241** 条；标签桥接 **1420** 条。
- 评论 **952,042** 条，全部为 `crawled`，`expanded` 0 条；整体好评率 **78.8%**；评论日期范围 2025-11-29 至 2026-12-01。
- 有评论的游戏 **68** 款；其余 18 款为榜单/目录游戏，暂无评论样本。
- 维度表：`dim_game=86`、`dim_genre=36`、`dim_tag=275`、`dim_developer=70`、`dim_publisher=53`、`dim_region=3`、`dim_date=398`。
- 抓取快照：`data/raw/json/2026-11-24/`；仓库只保留少量原始样本，全量原始 JSON 不随仓库分发。

> **数据真实性说明**：`fact_review` 全部为 `crawled`，没有 `expanded` 行。项目在约 95 万条真实评论处停止补抓，未用模板扩样凑 100 万；页面与图表按 **952,042** 口径，报告/PPT 需同步更新，避免再出现 `1,000,200` 或“扩样”旧口径。

## 三、技术栈

- **语言**：Python 3.10+（推荐 3.13）
- **数据处理**：pandas、NumPy、openpyxl
- **数据库**：MySQL 8.0、PyMySQL、SQL
- **可视化**：Matplotlib、Seaborn、Chart.js
- **Web**：Flask、Jinja2
- **采集**：requests

## 四、快速开始

### 1. 前置

- Python 3.10+（推荐 3.13）
- MySQL 8.0（默认 `127.0.0.1:3306`；排序规则使用 `utf8mb4_0900_ai_ci`，MySQL 5.7 不支持）

### 2. 安装 Python 依赖

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 配置数据库连接

```powershell
Copy-Item config\db.example.json config\db.json
# 编辑 config\db.json，填入本机 MySQL 的 host / port / user / password
```

`config/db.json` 已被 `.gitignore` 排除，不要把真实密码提交到仓库。Flask 和 Python 脚本都优先读取该文件，也可以用环境变量覆盖。

### 4. 准备数据库（二选一）

#### 方式 A（推荐）：导入整库包

仓库不包含 418 MB 的 `reviews.csv` 和约 428 MB 的原始 JSON。向项目负责人获取整库包：

- `steam_dw_share.zip`（约 173 MB，解压得到 `steam_dw_share.sql`，约 452 MB）
- 或直接获取 `steam_dw_share.sql`

整库包已包含 `steam_dw` 的表结构、952,042 条评论、维表/桥表和图表所需数据，导入后即可运行：

```powershell
& "C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -uroot -p --default-character-set=utf8mb4 -e "source C:/path/to/steam_dw_share.sql"
```

> 注意：dump 内含 `DROP TABLE` / `CREATE TABLE`，会重建 `steam_dw` 中的同名表。不要导入到已有重要数据的库。

#### 方式 B：从全量清洗 CSV 重建

如果拿到的是全量清洗文件，而不是整库包，将以下文件放入 `data/clean/`：

- `reviews.csv`（约 418 MB，952,042 行）
- `games.csv`、`region_sales.csv`
- `bridge_game_genre.csv`、`bridge_game_tag.csv`

然后按顺序执行：

```powershell
python src\db\init_db.py
python src\db\load_dw.py
python src\db\ensure_indexes.py
```

> **不要运行 `run\bootstrap.ps1`**。它是旧版“扩样到 100 万”的一键脚本，会追加 100 万条 `expanded` 数据；当前项目不使用扩样，运行后会把库变成约 195 万条，与页面、图表、报告口径不一致。

### 5. 启动 Flask 展示端（5000）

```powershell
.\run\start_web.ps1
```

访问 <http://127.0.0.1:5000>；健康检查 `/api/health`。

### 6. 重新生成图表（可选）

```powershell
python src\charts\make_charts.py
python src\charts\make_charts_plus.py
```

图表输出到 `data/charts/`，索引文件为 `data/charts/chart_index.json`。

### 7. 测试

```powershell
python -m pytest tests -q
```

## 五、核心代码

| 模块 | 文件 | 作用 |
|---|---|---|
| 采集 | `src/crawler/steam_api.py`、`src/crawler/run_crawl.py` | 调用 Steam 接口，抓取游戏、榜单、评论 |
| 清洗 | `src/clean/build_dataset.py` | pandas 读取 JSON/JSONL，清洗后输出 CSV/JSONL 和 `data_quality_report.json` |
| Excel 导出 | `src/clean/export_excel.py` | pandas 读取 CSV，导出 Excel |
| 入仓 | `src/db/load_dw.py` | pandas 读 CSV + PyMySQL 多值 INSERT，事务提交/回滚，写 `etl_log` |
| 建表 | `src/db/init_db.py`、`sql/01`–`sql/06` | 创建数据库、维度表、桥表、事实表、视图 |
| 索引 | `src/db/ensure_indexes.py` | 创建覆盖索引和辅助索引 |
| 图表 | `src/charts/make_charts.py` | Matplotlib 生成 9 张图 |
| 图表 | `src/charts/make_charts_plus.py` | Pandas 内置绘图 + Seaborn 生成 5 张图，含 `np.log10` |
| Web | `src/web/app.py` | Flask 路由、MySQL 查询、页面渲染 |
| 数据库连接 | `src/web/db.py`、`src/db/connection.py` | PyMySQL 连接与查询封装 |

## 六、Flask 页面

| 路由 | 页面/接口 | 内容 |
|---|---|---|
| `/` | 首页 | 项目概览、核心指标、图表入口 |
| `/games` | 游戏库 | 游戏列表、筛选、详情入口 |
| `/game/<id>` | 游戏详情 | 价格、折扣、好评率、品类、标签、评论摘要 |
| `/rankings` | 区域榜单 | CN / HK / GLOBAL 榜单对比 |
| `/analysis` | 市场分析 | 品类、标签、价格、折扣、评论趋势、语言分布 |
| `/api/analysis-data` | 分析数据接口 | 返回 `/analysis` 页面所需的 JSON |
| `/recommend` | 个性化推荐 | 按品类 + 标签权重推荐相似游戏 |
| `/api/health` | 健康检查 | 游戏数、评论数、数据库状态 |
| `/chart/<filename>` | 图表 | 返回 `data/charts/` 下的图片 |

## 七、与课程实验对应

| 课程实验 | 对应情况 | 项目落点 |
|---|---|---|
| 实验1 环境搭建 | 部分对应 | Python 3.13、依赖安装、脚本运行；未使用 Jupyter Notebook |
| 实验2 NumPy | 少量对应 | `make_charts_plus.py` 的 `np.log10` 评论数对数化 |
| 实验3 Pandas 读写 CSV/MySQL/JSON | **重点对应** | `build_dataset.py`、`export_excel.py`、`load_dw.py` 大量使用 pandas 读写 CSV/JSON；MySQL 读写使用 PyMySQL |
| 实验4 Pandas 数据合并 | 逻辑对应 | 未直接使用 `pd.merge`/`pd.concat`；表关联主要在 SQL JOIN 和字典映射中完成 |
| 实验5 Matplotlib | **重点对应** | `make_charts.py` 生成 9 张图 |
| 实验6 RFM | 不适用 | 数据为游戏评论，不是用户交易数据，未套用 RFM |
| 实验7 Pandas 内置绘图 | **重点对应** | `make_charts_plus.py` 的 `frame.plot(kind="bar", stacked=True)` |
| 实验8 Seaborn | **重点对应** | `sns.heatmap`、`sns.boxplot`、`sns.lmplot`、`sns.set_theme` |

## 八、目录结构

```text
steam_game_analysis/
├─ config/                  db.example.json
├─ data/                    raw / clean / charts / exports
│  ├─ clean/                小体量清洗结果；全量 reviews.csv 单独交付
│  └─ charts/               14 张图表及 chart_index.json
├─ docs/                    环境说明、数据库特性验证等
├─ etl/                     历史 ETL 辅助脚本
├─ scripts/                 数据库实验与运维脚本
├─ sql/                     01–06 建库建表
├─ src/                     crawler / clean / charts / db / web
├─ tests/                   pytest 用例
├─ run/                     start_web、start_mysql 等启动脚本
├─ requirements.txt
└─ README.md
```

## 九、常见问题

**连不上 MySQL**：确认实例启动、端口与账号正确；默认主库为 **3306**。新机器只跑单库时，把 `config/db.json` 的端口改成自己的主库端口即可。

**初始化报 `Unknown database`**：先执行 `python src\db\init_db.py`。

**仓库为什么没有 `reviews.csv`**：全量文件约 418 MB，超过 GitHub 单文件 100 MB 限制；请使用 `steam_dw_share.sql` 整库包，或单独获取全量 CSV 后按“方式 B”重建。

**能不能扩样到 100 万**：当前项目不使用扩样。`etl\expand_reviews.py` 和 `run\bootstrap.ps1` 是旧版流程，已停用；运行会把 `fact_review` 变成约 195 万条，且 `data_origin='expanded'`，与当前页面、图表、报告不一致。

**图表中文变方框**：安装中文字体（Windows 自带 SimHei；Linux 装 Noto Sans CJK）。

## 十、说明

- `config/db.json`、日志、缓存文件已被 `.gitignore` 排除。
- 原始数据采集时间为 2026-11-24；`fact_review` 全部为真实抓取评论，无扩样数据。
- 报告的 DOCX/PDF 不随仓库分发，仓库只保留可运行代码、文档、图表和小体量数据。
