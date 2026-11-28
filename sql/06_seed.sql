-- 06_seed.sql
-- 基础维度种子数据；dim_date 由 src/db/init_db.py 生成 2026 全年日期

USE steam_dw;

INSERT INTO dim_region (region_code, region_name, currency)
VALUES
    ('CN', '中国区', 'CNY'),
    ('HK', '香港区', 'HKD'),
    ('GLOBAL', '全球区', 'USD')
ON DUPLICATE KEY UPDATE
    region_name = VALUES(region_name),
    currency = VALUES(currency);

INSERT INTO dim_genre (genre_name)
VALUES
    ('Action'), ('Adventure'), ('RPG'), ('Strategy'), ('Simulation'),
    ('Sports'), ('Racing'), ('Indie'), ('Casual'), ('Massively Multiplayer'),
    ('Free to Play'), ('Early Access'), ('Utilities'), ('Video Production'),
    ('Web Publishing'), ('Design & Illustration'), ('Animation & Modeling'),
    ('Audio Production'), ('Photo Editing'), ('Software Training')
ON DUPLICATE KEY UPDATE genre_name = VALUES(genre_name);

INSERT INTO dim_tag (tag_name, category)
VALUES
    ('Singleplayer', '玩法'),
    ('Multiplayer', '玩法'),
    ('Co-op', '玩法'),
    ('Online Co-op', '玩法'),
    ('Local Co-op', '玩法'),
    ('PvP', '玩法'),
    ('Online PvP', '玩法'),
    ('Shared/Split Screen', '玩法'),
    ('Cross-Platform Multiplayer', '玩法'),
    ('Steam Achievements', '平台'),
    ('Full controller support', '平台'),
    ('Partial Controller Support', '平台'),
    ('Steam Trading Cards', '平台'),
    ('Steam Cloud', '平台'),
    ('Remote Play on TV', '平台'),
    ('Remote Play Together', '平台'),
    ('Steam Leaderboards', '平台'),
    ('Steam Workshop', '平台'),
    ('In-App Purchases', '商店'),
    ('Commentary available', '内容')
ON DUPLICATE KEY UPDATE
    category = VALUES(category);
