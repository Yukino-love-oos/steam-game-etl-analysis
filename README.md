# 基于 ETL 的 Steam 游戏市场数据分析与推荐系统

一个可本地部署的课程综合项目：**Python 采集/清洗 → MySQL 8.0 星型数仓（95 万级真实评论）→ Kettle 转换 → Spring Boot + 主从读写分离 → Flask / Spring Boot 双展示端**。

> **当前数据口径**：`fact_review` 共 **952,042** 条，全部 `data_origin='crawled'`，不使用模板扩样。仓库只保留代码、文档、图表和小体量清洗结果，不含 418 MB 的 `reviews.csv` 和约 428 MB 的原始 JSON；完整数据通过整库包 `steam_dw_share.sql` 交付。

## 一、项目能力与评分标准对照

| 评分要求 | 本项目实现 | 证据 |
|---|---|---|
| 自选题目、业务闭环、≥3 类角色、≥5 个核心流程 | Steam 市场分析；ADMIN / ANALYST / PLAYER 三类角色；登录、游戏检索、区域榜单、市场分析、个性化推荐、收藏、用户角色管理 7 条流程 | `backend/`、`docs/评分标准对照.md` |
| 索引设计与失效分析 | 主键/唯一键/普通索引/外键齐全；补充 `(game_id, voted_up)` 覆盖索引；给出 `YEAR()`、前置通配符、表达式计算导致失效的 EXPLAIN | `docs/数据库高级特性验证.md` |
| SQL 优化与 EXPLAIN 验证 | 同一统计查询：优化前 3181 ms，补覆盖索引后 16.4 ms（首次；热缓存 4.64 ms，`EXPLAIN ANALYZE` 实测） | 同上 |
| 事务与并发控制 | 事务提交/回滚、REPEATABLE READ / READ COMMITTED 对比、`SELECT ... FOR UPDATE` 行锁等待超时（错误码 1205） | `scripts/transaction_demo.py` |
| 主键、外键与约束 | 7 维 + 2 桥 + 2 事实，全部主键/外键/唯一键；评论、榜单事实表外键关联维度 | `sql/03_create_dw.sql` |
| binlog 恢复 | 全量备份 + `mysqlbinlog` 按位置回放：模拟误删后从 3 行恢复到 5 行 | `scripts/pitr_demo.ps1` |
| 主从复制或读写分离 | MySQL **3306 主库 → 3308 从库**，ROW 复制，`Seconds_Behind_Source=0`；Spring Boot 按 GET/写请求路由 | `scripts/setup_replica.ps1`、`backend/.../RoutingDataSource.java` |
| 核心业务表 ≥10 张 | 数据仓库 11 张（7 维 + 2 桥 + 2 事实），另有用户/角色/收藏 4 张 | `sql/` |
| 核心数据规模 | `fact_review` **952,042 行**（约 95 万），全部真实抓取；可现场 `COUNT`、分页、聚合 | 本文“数据快照”、`/api/health` |
| Spring Boot 及中间件 | Spring Boot 3.3.5 + JDBC + HikariCP + Redis 缓存 + MySQL 主从 | `backend/` |
| 可本地部署运行 | 导入整库包即可运行；`run/start_backend.ps1`、`run/start_web.ps1` 分服务启动；从库未启动时自动退化为单库 | 本文“快速开始” |
| AI / Agent 加分项 | 按课程要求不实现 | — |

## 二、数据快照

- 去重游戏 **86** 款；区域榜单覆盖 CN 50 条、HK 50 条、GLOBAL 48 条，共 **148** 条
- 品类桥接 **241** 条；标签桥接 **1420** 条
- 评论 **952,042** 条：`data_origin='crawled'` 952,042 条，`expanded` 0 条；整体好评率 **78.8%**；评论日期范围 2025-11-29 至 2026-12-01
- 有评论的游戏 **68** 款（其余 18 款为榜单/目录游戏，暂无评论样本）
- 维度：`dim_game=86`、`dim_genre=36`、`dim_tag=275`、`dim_developer=70`、`dim_publisher=53`、`dim_region=3`、`dim_date=398`
- 抓取快照：`data/raw/json/2026-11-24/`；仓库只保留少量原始样本，全量原始 JSON 不随仓库分发

> **数据真实性说明**：`fact_review` 全部为 `crawled`，没有 `expanded` 行。项目在约 95 万条真实评论处停止补抓，未用模板扩样凑 100 万；页面与图表按 **952,042** 口径，报告/PPT 需同步更新，避免再出现 `1,000,200` 或“扩样”旧口径。

## 三、技术栈

- **数据层**：MySQL 8.0（主库 **3306**、从库 **3308**）、InnoDB、binlog、主从复制
- **ETL**：Python 3.10+、pandas、numpy、PyMySQL、openpyxl；Kettle 9（可选）
- **后端**：Java 17、Spring Boot 3.3.5、Spring JDBC、HikariCP、Redis（可选缓存）、PBKDF2 口令散列
- **前端**：Flask + Jinja2（展示端，5000）、Spring Boot 内置静态控制台（8080）
- **可视化**：Matplotlib、Seaborn、Chart.js

## 四、快速开始（新电脑从零跑通）

### 1. 前置

- Python 3.10+（推荐 3.13）
- MySQL 8.0（默认 `127.0.0.1:3306`；排序规则使用 `utf8mb4_0900_ai_ci`，MySQL 5.7 不支持）
- JDK 17（Spring Boot 需要）
- Maven 3.9+（仅首次从源码构建 jar 时需要；直接使用已构建 jar 可不装）
- 可选：Redis（分析接口缓存）、Kettle 9（转换作业）

### 2. 克隆与 Python 依赖

```powershell
git clone https://github.com/Yukino-love-oos/steam-game-etl-analysis.git
cd steam-game-etl-analysis

python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. 配置数据库连接

```powershell
Copy-Item config\db.example.json config\db.json
# 编辑 config\db.json，填入本机 MySQL 的 host / port / user / password
```

`config/db.json` 已被 `.gitignore` 排除，不要把真实密码提交到仓库。后端、Flask、Python 脚本都优先读取该文件；也可以用环境变量覆盖。

### 4. 准备数据库（二选一）

#### 方式 A（推荐）：导入整库包

仓库不包含 418 MB 的 `reviews.csv` 和约 428 MB 的原始 JSON。向项目负责人获取整库包：

- `steam_dw_share.zip`（约 173 MB，解压得到 `steam_dw_share.sql`，约 452 MB）
- 或直接获取 `steam_dw_share.sql`

整库包已包含 `steam_dw` 的表结构、952,042 条评论、维表/桥表、应用账号，导入后即可运行：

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

### 5. 启动 Spring Boot 控制台（8080）

从源码构建：

```powershell
$env:JAVA_HOME = "C:\path\to\jdk-17"
$env:MAVEN_HOME = "C:\path\to\apache-maven-3.9.9"
.\run\start_backend.ps1 -Build
```

如果已拿到构建好的 `steam-dw-backend.jar`，放到 `backend\target\` 后直接启动，不需要 Maven：

```powershell
.\run\start_backend.ps1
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
- 主从：**3306 → 3308**，`server-id=1/2`，ROW 格式；`/api/system/db` 返回 IO/SQL 线程与延迟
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
| GET | `/api/reviews?gameId=&page=&size=` | 评论分页 |
| GET | `/api/recommend?gameId=&size=` | 同品类/标签加权推荐 |
| GET | `/api/analysis/{overview,genres,tags,price-bands,review-trend,languages}` | 市场分析（ANALYST/ADMIN） |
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
│  ├─ clean/                小体量清洗结果；全量 reviews.csv 单独交付
│  └─ charts/               按当前库重新生成的图表
├─ docs/                    环境说明、评分对照、数据库特性验证、截图
├─ etl/
│  ├─ kettle/               3 ktr + 1 kjb
│  └─ expand_reviews.py     历史扩样脚本（已停用，不参与当前数据链路）
├─ scripts/
│  ├─ setup_replica.ps1     主从复制搭建
│  ├─ transaction_demo.py   事务/隔离/行锁
│  └─ pitr_demo.ps1         binlog 时间点恢复
├─ sql/                     01–06 建库建表；07 应用账号表（启动自动建）
├─ src/                     crawler / clean / charts / db / web
├─ tests/                   23 个 pytest 用例
└─ run/                     start_web、start_backend、start_redis、Kettle
```

## 九、常见问题

**连不上 MySQL**：确认实例启动、端口与账号正确；当前主库为 **3306**，从库为 **3308**。新机器只跑单库时，把 `config/db.json` 的端口改成自己的主库端口即可。

**从库未启动，后端会崩吗**：不会。启动时探测 3308，不可用则读写都走主库，日志提示“读写分离退化为单库模式”。

**初始化报 `Unknown database`**：先执行 `python src\db\init_db.py`。

**仓库为什么没有 `reviews.csv`**：全量文件约 418 MB，超过 GitHub 单文件 100 MB 限制；请使用 `steam_dw_share.sql` 整库包，或单独获取全量 CSV 后按“方式 B”重建。

**能不能扩样到 100 万**：当前项目不使用扩样。`etl\expand_reviews.py` 和 `run\bootstrap.ps1` 是旧版流程，已停用；运行会把 `fact_review` 变成约 195 万条，且 `data_origin='expanded'`，与当前页面、图表、报告不一致。

**图表中文变方框**：安装中文字体（Windows 自带 SimHei；Linux 装 Noto Sans CJK）。

**Kettle 连接失败**：同时修改 `.ktr` 里的 `<port>` 和 `<code>PORT_NUMBER</code>` 属性，或设置 `KETTLE_DB_HOST/PORT/USER/PASSWORD` 后运行 `run\run_kettle.ps1`。

## 十、说明

- `config/db.json`、日志、Maven `target/` 已被 `.gitignore` 排除。
- 原始数据采集时间为 2026-11-24；`fact_review` 全部为真实抓取评论，无扩样数据。
- 报告的 DOCX/PDF 不随仓库分发，仓库只保留可运行代码、文档、图表和小体量数据。
