# 基于 ETL 的 Steam 游戏市场数据分析与推荐系统

以 Steam 中国大陆区、中国香港区、全球区热销榜为数据域，完成 **采集 → 清洗 → Kettle 转换 → MySQL 星型数仓 → 可视化 → Flask 展示 → 加权推荐** 的完整链路。

仓库自带 2026-11-24 的原始数据、清洗结果和 14 张图表，克隆后初始化数据库即可运行，不需要重新爬取。

![首页](docs/screenshots/home.png)

## 功能

| 模块 | 说明 |
|---|---|
| 数据采集 | Steam 搜索页、appdetails、标签、评论；三区榜单 |
| 数据清洗 | 去重、类型转换、伪空值处理、IQR 价格异常标记、品类/标签桥接表 |
| 文件增量监控 | 对 269 个原始文件做 SHA-256 比对，识别新增/变更/跳过，结果写入 `file_monitor` |
| 数仓入仓 | PyMySQL 事务批量写入，维度映射，批次记录到 `etl_log` |
| Kettle 转换 | 3 个 KTR + 1 个 KJB：Excel→MySQL、MySQL→MySQL、Switch/Case 价格分带 |
| 可视化 | Matplotlib + Seaborn，14 张图表 |
| Web 展示 | 6 个页面：首页、游戏库、详情、榜单、分析、推荐 |
| 推荐 | 按最佳排名、折扣、免费游戏加权打分 |

## 数据快照

- 去重游戏 **86** 款（CN 50 / HK 50 / GLOBAL 48）
- 区域榜单 **148** 条，评论 **200** 条
- 品类桥接 **241** 条，标签桥接 **1420** 条
- 原始文件 **269** 个，清洗后 `dim_game=86`、`fact_region_sales=148`、`fact_review=200`
- etl_log 批次：`batch_20261124_094107`、`batch_20261124_regions`；file_monitor 批次：`batch_20261127_filemonitor`（首轮 269 新增，二轮 0 新增 / 269 跳过）

> 评论只覆盖《双人成行》《双影奇境》两款游戏，情感与时间趋势结论仅代表样本。

## 技术栈

Python 3.13（3.10+ 可运行）、pandas、numpy、PyMySQL、Flask、Matplotlib、Seaborn、MySQL 8.0、Kettle 9（可选）。

## 快速开始

### 1. 准备

- Python 3.10+
- MySQL 8.0（已启动，记下 host / port / 用户名 / 密码）
- 可选：Kettle 9 + JDK 8（只有跑 Kettle 转换时需要）

### 2. 克隆与安装依赖

```powershell
git clone <仓库地址>
cd steam_game_analysis

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

Linux / macOS：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置数据库

任选一种，**不要把真实密码提交到仓库**。

方式 A：环境变量（推荐）

```powershell
$env:STEAM_DB_HOST = "127.0.0.1"
$env:STEAM_DB_PORT = "3306"
$env:STEAM_DB_USER = "root"
$env:STEAM_DB_PASSWORD = "你的MySQL密码"
```

方式 B：配置文件

```powershell
Copy-Item config\db.example.json config\db.json
# 编辑 config\db.json 填入本机信息；该文件已被 .gitignore 排除
```

优先级：环境变量 > `config/db.json` > 默认 `127.0.0.1:3306`。

### 4. 初始化并跑通全链路

```powershell
.\run\bootstrap.ps1 -SkipInstall
```

等价的手动命令：

```powershell
python src\db\init_db.py
python src\clean\build_dataset.py
python src\clean\export_excel.py
python src\db\load_dw.py
python src\charts\make_charts.py
python src\charts\make_charts_plus.py
python src\db\file_monitor.py --apply
```

### 5. 启动 Web

```powershell
.\run\start_web.ps1
```

访问 <http://127.0.0.1:5000>，健康检查：<http://127.0.0.1:5000/api/health>

端口被占用时可改：`$env:APP_PORT = "5001"`。

### 6. 单元测试

```powershell
python -m pytest tests -q
```

预期 `23 passed`。`test_db_write.py` 需要本机 MySQL（使用独立库 `steam_test`）。

## 页面

| 路由 | 内容 |
|---|---|
| `/` | 首页总览、TOP6、品类结构 |
| `/games` | 游戏库、品类筛选、分页 |
| `/game/<game_id>` | 详情、标签、榜单表现、评论、同类推荐 |
| `/rankings` | CN / HK / GLOBAL 区域榜单 |
| `/analysis` | 14 张图表、清洗质量、价格/折扣 |
| `/recommend` | 按品类、标签、最高价格推荐 |
| `/api/health` | 数据量与健康状态 |

推荐公式：`score = 92 − 最佳排名 × 1.2 + 折扣 × 0.15 + 免费加成 4`，截断到 0–100。

![分析页](docs/screenshots/analysis.png)
![推荐页](docs/screenshots/recommend.png)

## 数据分层

```
data/raw/json/2026-11-24/{CN,HK,GLOBAL}/   原始 JSON（269 个文件）
        │  Pandas 清洗
        ▼
data/clean/*.csv|jsonl                     清洗结果
        │  PyMySQL 事务入仓
        ▼
steam_stage  →  steam_dw（星型模型）  →  steam_metadata（etl_log、file_monitor）
        │
        ├── Matplotlib 图表（data/charts）
        └── Flask 页面
```

星型模型：`dim_game`、`dim_genre`、`dim_tag`、`dim_developer`、`dim_publisher`、`dim_region`、`dim_date`，桥接表 `bridge_game_genre`、`bridge_game_tag`，事实表 `fact_region_sales`、`fact_review`。

## Kettle（可选）

仓库已附带生成好的 `ktr` / `kjb`，不需要重新生成。运行前把连接改成自己的 MySQL：

- 文件：`etl/kettle/ktr_01_game_excel_to_mysql.ktr`、`ktr_02_...`、`ktr_03_...`
- 需要修改两处：`<port>` 和 `<code>PORT_NUMBER</code>` 下的 `<attribute>`
- 默认连接为 `kettle / 123456`，可改成自己的账号

```powershell
$env:KETTLE_HOME = "C:\path\to\data-integration"
.\run\run_kettle.ps1
```

没有安装 Kettle 时该脚本会直接跳过，不影响 Python 链路。

## 目录结构

```
steam_game_analysis/
├─ config/            db.example.json
├─ data/
│  ├─ raw/json/       原始数据（269 个文件）
│  ├─ clean/          清洗结果
│  ├─ charts/         14 张图表
│  └─ exports/        Excel 与 Kettle 分带结果
├─ etl/kettle/        3 个 ktr、1 个 kjb
├─ sql/               01–06 建库、建表、视图、种子
├─ src/
│  ├─ crawler/        采集
│  ├─ clean/          清洗
│  ├─ charts/         图表
│  ├─ db/             连接、初始化、入仓、文件监控
│  └─ web/            Flask 应用与模板
├─ tests/             23 个用例
└─ run/               bootstrap、启动 Web、Kettle（可选）
```

## 常见问题

**连不上 MySQL**：确认服务已启动、端口正确；`STEAM_DB_PORT` 默认 3306，本项目早期环境使用 3307，按自己的实例设置。

**初始化报 `Unknown database`**：先执行 `python src\db\init_db.py`。

**图表中文变方框**：安装中文字体（Windows 自带 SimHei；Linux 可装 Noto Sans CJK）。

**页面无数据**：确认 `bootstrap.ps1` 全部步骤成功，再查看 `/api/health` 返回的数量。

## 说明

- `config/db.json` 含密码，已被 `.gitignore` 排除；提交前确认没有被跟踪。
- 原始数据仅用于课程作业演示，采集时间为 2026-11-24。
- `src/db/str_util.py` 为伪空值处理工具模块，入仓链路使用参数化 SQL，该模块由单元测试覆盖。
