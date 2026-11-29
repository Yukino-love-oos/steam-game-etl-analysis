# 基于 ETL 的 Steam 游戏市场数据分析与推荐系统

一个可本地部署的课程综合项目：**Python 采集/清洗 → MySQL 星型数仓（百万级评论）→ Kettle 转换 → Spring Boot + Redis + 主从读写分离 → Flask / Spring Boot 双展示端**。

仓库自带 2026-11-24 的原始数据、清洗结果、Excel 与图表；克隆后按本文档初始化数据库即可运行，不需要重新爬取。

## 一、项目能力与评分标准对照

| 评分要求 | 本项目实现 | 证据 |
|---|---|---|
| 自选题目、业务闭环、≥3 类角色、≥5 个核心流程 | Steam 市场分析；ADMIN / ANALYST / PLAYER 三类角色；登录、游戏检索、区域榜单、市场分析、个性化推荐、收藏、用户角色管理 7 条流程 | `backend/`、`docs/评分标准对照.md` |
| 索引设计与失效分析 | 主键/唯一键/普通索引/外键齐全；补充 `(game_id, voted_up)` 覆盖索引；给出 `YEAR()`、前置通配符、表达式计算导致失效的 EXPLAIN | `docs/数据库高级特性验证.md` |
| SQL 优化与 EXPLAIN 验证 | 同一统计查询：优化前 1357 ms，补覆盖索引后 3.35 ms（`EXPLAIN ANALYZE` 实测） | 同上 |
| 事务与并发控制 | 事务提交/回滚、REPEATABLE READ / READ COMMITTED 对比、`SELECT ... FOR UPDATE` 行锁等待超时（错误码 1205） | `scripts/transaction_demo.py` |
| 主键、外键与约束 | 7 维 + 2 桥 + 2 事实，全部主键/外键/唯一键；评论、榜单事实表外键关联维度 | `sql/03_create_dw.sql` |
| binlog 恢复 | 全量备份 + `mysqlbinlog` 按位置回放：模拟误删后从 3 行恢复到 5 行 | `scripts/pitr_demo.ps1` |
| 主从复制或读写分离 | MySQL 3307 主库 → 3308 从库，ROW 复制，Seconds_Behind_Source=0；Spring Boot 按 GET/写请求路由 | `scripts/setup_replica.ps1`、`backend/.../RoutingDataSource.java` |
| 核心业务表 ≥10 张 | 数据仓库 11 张（7 维 + 2 桥 + 2 事实），另有用户/角色/收藏 4 张 | `sql/` |
| 核心数据 ≥100 万条 | `fact_review` 共 **1,000,200** 行（200 行真实抓取 + 1,000,000 行扩样），可现场 `COUNT`、分页、聚合 | `etl/expand_reviews.py` |
| Spring Boot 及中间件 | Spring Boot 3.3.5 + JDBC + HikariCP + Redis 缓存 + MySQL 主从 | `backend/` |
| 可本地部署运行 | `run/bootstrap.ps1` 一键建库入仓；`run/start_backend.ps1` 启动；从库未启动时自动退化为单库 | 本文“快速开始” |
| AI / Agent 加分项 | 按课程要求不实现 | — |

## 二、数据快照

- 去重游戏 **86** 款（CN 50 / HK 50 / GLOBAL 48）
- 区域榜单 **148** 条；品类桥接 **241** 条；标签桥接 **1420** 条
- 评论 **1,000,200** 条：其中 `data_origin='crawled'` 200 条为 Steam 页面真实抓取，`data_origin='expanded'` 1,000,000 条为基于种子评论的模板化扩样
- 维度：`dim_game=86`、`dim_genre=36`、`dim_tag=275`、`dim_developer=70`、`dim_publisher=53`、`dim_region=3`、`dim_date=365`
- 原始文件 **269** 个；`etl_log` 批次含 `batch_20261124_094107`、`batch_20261124_regions`、`batch_20261129_expand`

> **数据真实性说明**：仓库不把扩样数据伪装成原始抓取。`fact_review.data_origin` 明确区分 `crawled` / `expanded`，管理端“用户与角色”页可直接看到两类行数。扩样只用于满足“百万级数据、可现场查询/聚合”的课程硬指标；真实抓取的 200 条评论、86 款游戏、148 条榜单均为原始数据。

## 三、技术栈

- **数据层**：MySQL 8.0（主库 3306/3307、从库 3308）、InnoDB、binlog、主从复制
- **ETL**：Python 3.10+、pandas、numpy、PyMySQL、openpyxl；Kettle 9（可选）
- **后端**：Java 17、Spring Boot 3.3.5、Spring JDBC、HikariCP、Redis（可选缓存）、PBKDF2 口令散列
- **前端**：Flask + Jinja2（展示端，5000）、Spring Boot 内置静态控制台（8080）
- **可视化**：Matplotlib、Seaborn、Chart.js

## 四、快速开始（新电脑从零跑通）

### 1. 前置

- Python 3.10+（推荐 3.13）
- MySQL 8.0（默认 `127.0.0.1:3306`，root 密码按本机设置）
- JDK 17（Spring Boot 需要）
- Maven 3.9+（仅首次构建 jar 时需要）
- 可选：Redis（分析接口缓存）、Kettle 9（转换作业）

### 2. 克隆与 Python 依赖

```powershell
git clone https://github.com/Yukino-love-oos/steam-game-etl-analysis.git
cd steam-game-etl-analysis

python -m venv .venv
.\.venv\Scripts\Activate.ps1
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
# 编辑 config\db.json；该文件已被 .gitignore 排除
```

优先级：环境变量 > `config/db.json` > 默认 `127.0.0.1:3306`。

### 4. 一键初始化（建库、入仓、扩样到 100 万、图表）

```powershell
.\run\bootstrap.ps1
```

只建基础数据、不扩样（快速体验）：

```powershell
$env:REVIEW_EXPAND = "0"
.\run\bootstrap.ps1 -SkipInstall
```

### 5. 启动 Spring Boot 控制台（8080）

![Spring Boot 控制台](docs/screenshots/spring_login.png)

```powershell
$env:JAVA_HOME = "C:\path\to\jdk-17"
$env:MAVEN_HOME = "C:\path\to\apache-maven-3.9.9"
.\run\start_backend.ps1 -Build
```

访问 <http://127.0.0.1:8080>，内置演示账号：

| 角色 | 用户名 | 密码 | 可见功能 |
|---|---|---|---|
| ADMIN 管理员 | `admin` | `admin123` | 全部 + 用户角色管理 + 主从状态 |
| ANALYST 分析师 | `analyst` | `analyst123` | 游戏库、榜单、分析、评论、推荐 |
| PLAYER 玩家 | `player` | `player123` | 游戏库、榜单、推荐、评论、收藏 |

### 6. 启动 Flask 展示端（5000，可选）

```powershell
.\run\start_web.ps1
```

访问 <http://127.0.0.1:5000>；健康检查 `/api/health`。

### 7. 启用主从复制与读写分离（可选，但评分需要）

```powershell
$env:MYSQL_BASE = "C:\path\to\mysql-8.0"
$env:MYSQL_PASSWORD = "你的MySQL密码"
.\scripts\setup_replica.ps1 -MasterPort 3306 -ReplicaPort 3308
```

脚本会：初始化 3308 数据目录 → 启动从库 → 建复制账号 → 全量备份 → 导入 → `CHANGE REPLICATION SOURCE` → `START REPLICA`。
Spring Boot 启动时探测 3308：可用则 GET 查询走从库，不可用则自动退化为单库，不会启动失败。

### 8. 启动 Redis（可选）

```powershell
$env:REDIS_HOME = "C:\path\to\redis"
.\run\start_redis.ps1
```

Redis 在线时 `/api/analysis/overview`、`/api/analysis/genres` 结果缓存 30–60 秒；离线自动跳过。

### 9. 测试

```powershell
python -m pytest tests -q          # 预期 23 passed
.\scripts\transaction_demo.py      # 事务/隔离级别/行锁
.\scripts\pitr_demo.ps1            # binlog 时间点恢复
```

## 五、业务角色与核心流程

| 流程 | 角色 | 入口 |
|---|---|---|
| 登录 / 注册 / 会话 | 全部 | `POST /api/auth/login`、`/register` |
| 游戏检索与详情 | 全部 | `GET /api/games`、`/api/games/{id}` |
| 区域榜单对比 | 全部 | `GET /api/rankings?region=CN` |
| 市场分析（品类/标签/价格/语言/趋势） | ANALYST、ADMIN | `GET /api/analysis/*` |
| 个性化推荐（品类+标签加权） | 全部 | `GET /api/recommend?gameId=` |
| 玩家收藏 | PLAYER、ADMIN | `GET/POST/DELETE /api/collection` |
| 用户与角色管理 | ADMIN | `GET /api/admin/users`、`PUT /api/admin/users/{id}/role` |
| 主从/复制状态 | ADMIN | `GET /api/system/db` |

鉴权：Session + 拦截器；密码 PBKDF2-HmacSHA256（12 万次迭代、随机盐），数据库中不存明文。

## 六、数据库设计与高级特性

- 星型模型：`dim_game`、`dim_genre`、`dim_tag`、`dim_developer`、`dim_publisher`、`dim_region`、`dim_date`；桥接 `bridge_game_genre`、`bridge_game_tag`；事实 `fact_region_sales`、`fact_review`
- 评论事实：`review_id` 主键，`game_id/date_id` 复合索引，`language`、`date_id`、`data_origin` 辅助索引；新增 `(game_id, voted_up)` 覆盖索引
- 事务：入仓脚本单事务提交/回滚；`transaction_demo.py` 演示回滚、RR/RC 隔离、行锁超时
- binlog：MySQL 8 默认开启；`pitr_demo.ps1` 完整演示“备份 → 误删 → 还原 → 回放 → 校验”
- 主从：3307 → 3308，`server-id=1/2`，ROW 格式；`/api/system/db` 返回 IO/SQL 线程与延迟
- 读写分离：GET 查询走从库，POST/PUT/DELETE 与登录/管理走主库；`RoutingDataSource` + ThreadLocal 实现

详细实测输出见 [`docs/数据库高级特性验证.md`](docs/数据库高级特性验证.md)，逐条评分对照见 [`docs/评分标准对照.md`](docs/评分标准对照.md)。

## 七、API 一览（Spring Boot）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 游戏/评论数、Redis 状态 |
| GET | `/api/system/db` | 主从端口、复制状态、Redis 地址 |
| POST | `/api/auth/login` `/register` `/logout` | 登录、注册、退出 |
| GET | `/api/auth/me` | 当前用户与角色 |
| GET | `/api/games?keyword=&genreId=&page=&size=` | 游戏分页检索 |
| GET | `/api/games/{id}` | 详情 + 品类/标签/评论汇总 |
| GET | `/api/rankings?region=` | 区域榜单 |
| GET | `/api/reviews?gameId=&page=&size=` | 百万评论分页 |
| GET | `/api/recommend?gameId=&size=` | 同品类/标签加权推荐 |
| GET | `/api/analysis/overview|genres|tags|price-bands|review-trend|languages` | 市场分析（ANALYST/ADMIN） |
| GET/POST/DELETE | `/api/collection` | 玩家收藏（PLAYER/ADMIN） |
| GET/PUT | `/api/admin/users`、`/api/admin/users/{id}/role` | 用户与角色（ADMIN） |
| DELETE | `/api/admin/cache` | 清理分析缓存（ADMIN） |

## 八、目录结构

```
steam_game_analysis/
├─ backend/                 Spring Boot 3.3.5 控制台（Java 17）
│  └─ src/main/java/com/steamdw/{auth,game,analysis,admin,player,config}
├─ config/                  db.example.json
├─ data/                    raw / clean / charts / exports
├─ docs/                    环境说明、评分对照、数据库特性验证、截图
├─ etl/
│  ├─ expand_reviews.py     百万评论扩样（幂等、可续跑）
│  └─ kettle/               3 ktr + 1 kjb
├─ scripts/
│  ├─ setup_replica.ps1     主从复制搭建
│  ├─ transaction_demo.py   事务/隔离/行锁
│  └─ pitr_demo.ps1         binlog 时间点恢复
├─ sql/                     01–06 建库建表；07 应用账号表（启动自动建）
├─ src/                     crawler / clean / charts / db / web
├─ tests/                   23 个 pytest 用例
└─ run/                     bootstrap、start_web、start_backend、start_redis、Kettle
```

## 九、常见问题

**连不上 MySQL**：确认实例启动、端口与账号正确；本项目本机演示用 3307 主库 / 3308 从库，新机器默认 3306。

**从库未启动，后端会崩吗**：不会。启动时探测 3308，不可用则读写都走主库，日志提示“读写分离退化为单库模式”。

**初始化报 `Unknown database`**：先执行 `python src\db\init_db.py`。

**扩样太慢/不想跑**：`$env:REVIEW_EXPAND="0"` 跳过；已有数据时可重复执行 `python etl\expand_reviews.py --rows 1000000`，脚本按 `batch_id` 续跑。

**图表中文变方框**：安装中文字体（Windows 自带 SimHei；Linux 装 Noto Sans CJK）。

**Kettle 连接失败**：同时修改 `.ktr` 里的 `<port>` 和 `<code>PORT_NUMBER</code>` 属性，或设置 `KETTLE_DB_HOST/PORT/USER/PASSWORD` 后运行 `run\run_kettle.ps1`。

## 十、说明

- `config/db.json`、日志、Maven `target/` 已被 `.gitignore` 排除。
- 原始数据仅用于课程作业演示，采集时间为 2026-11-24；扩样数据已在字段与文档中标注。
- 报告的 DOCX/PDF 不随仓库分发，仓库只保留可运行代码与数据。
