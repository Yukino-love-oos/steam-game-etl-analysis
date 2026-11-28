-- 05_views.sql
-- 供 Flask、Matplotlib、FineBI 使用的分析视图

USE steam_dw;

CREATE OR REPLACE VIEW v_region_top AS
SELECT region_code, region_name, currency, game_id, rank_num, title, price, discount, rank_change, heat_value, stat_date
FROM (
    SELECT
        r.region_code,
        r.region_name,
        r.currency,
        g.game_id,
        f.rank_num,
        g.title,
        f.price,
        f.discount,
        f.rank_change,
        f.heat_value,
        d.date AS stat_date,
        ROW_NUMBER() OVER (PARTITION BY f.region_id ORDER BY f.rank_num ASC) AS rn
    FROM fact_region_sales f
    JOIN dim_game g ON g.game_id = f.game_id
    JOIN dim_region r ON r.region_id = f.region_id
    JOIN dim_date d ON d.date_id = f.date_id
    WHERE f.rank_num IS NOT NULL
) t
WHERE rn <= 10;

CREATE OR REPLACE VIEW v_region_trend AS
SELECT
    d.date AS stat_date,
    r.region_name,
    COUNT(DISTINCT f.game_id) AS game_count,
    ROUND(AVG(f.price), 2) AS avg_price,
    ROUND(AVG(f.heat_value), 2) AS avg_heat
FROM fact_region_sales f
JOIN dim_date d ON d.date_id = f.date_id
JOIN dim_region r ON r.region_id = f.region_id
GROUP BY d.date, r.region_name;

CREATE OR REPLACE VIEW v_genre_share AS
SELECT
    ge.genre_name,
    COUNT(DISTINCT bg.game_id) AS game_count,
    ROUND(COUNT(DISTINCT bg.game_id) / NULLIF((SELECT COUNT(*) FROM dim_game), 0), 4) AS share,
    ROUND(AVG(g.review_score), 2) AS avg_review_score
FROM dim_genre ge
LEFT JOIN bridge_game_genre bg ON bg.genre_id = ge.genre_id
LEFT JOIN dim_game g ON g.game_id = bg.game_id
GROUP BY ge.genre_id, ge.genre_name;

CREATE OR REPLACE VIEW v_tag_demand AS
SELECT
    ta.tag_name,
    COUNT(DISTINCT bt.game_id) AS game_count,
    ROUND(COUNT(DISTINCT bt.game_id) / NULLIF((SELECT COUNT(*) FROM dim_game), 0), 4) AS share,
    ROUND(AVG(g.review_score), 2) AS avg_review_score
FROM dim_tag ta
LEFT JOIN bridge_game_tag bt ON bt.tag_id = ta.tag_id
LEFT JOIN dim_game g ON g.game_id = bt.game_id
GROUP BY ta.tag_id, ta.tag_name;

CREATE OR REPLACE VIEW v_price_bands AS
SELECT
    CASE
        WHEN g.price = 0 THEN '免费'
        WHEN g.price < 20 THEN '0-20'
        WHEN g.price < 50 THEN '20-50'
        WHEN g.price < 100 THEN '50-100'
        ELSE '100+'
    END AS price_band,
    COUNT(*) AS game_count,
    ROUND(COUNT(*) / NULLIF((SELECT COUNT(*) FROM dim_game WHERE currency = 'CNY'), 0), 4) AS share,
    ROUND(AVG(g.review_score), 2) AS avg_review_score
FROM dim_game g
WHERE g.currency = 'CNY'
GROUP BY price_band
ORDER BY MIN(g.price);

CREATE OR REPLACE VIEW v_discount_analysis AS
SELECT
    CASE
        WHEN g.discount = 0 THEN '无折扣'
        WHEN g.discount < 20 THEN '1-19%'
        WHEN g.discount < 50 THEN '20-49%'
        WHEN g.discount < 75 THEN '50-74%'
        ELSE '75%+'
    END AS discount_band,
    COUNT(*) AS game_count,
    ROUND(AVG(g.discount), 2) AS avg_discount,
    ROUND(AVG(g.review_score), 2) AS avg_review_score
FROM dim_game g
GROUP BY discount_band
ORDER BY MIN(g.discount);

CREATE OR REPLACE VIEW v_review_sentiment AS
SELECT
    g.game_id,
    g.title,
    fr.language,
    COUNT(*) AS review_count,
    ROUND(SUM(CASE WHEN fr.voted_up = 1 THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 4) AS positive_rate,
    ROUND(AVG(fr.playtime), 1) AS avg_playtime
FROM fact_review fr
JOIN dim_game g ON g.game_id = fr.game_id
GROUP BY g.game_id, g.title, fr.language;

CREATE OR REPLACE VIEW v_developer_output AS
SELECT
    COALESCE(dev.developer_name, '未知') AS developer_name,
    COALESCE(pub.publisher_name, '未知') AS publisher_name,
    COUNT(DISTINCT g.game_id) AS game_count,
    ROUND(AVG(g.review_score), 2) AS avg_review_score
FROM dim_game g
LEFT JOIN dim_developer dev ON dev.developer_id = g.developer_id
LEFT JOIN dim_publisher pub ON pub.publisher_id = g.publisher_id
GROUP BY dev.developer_name, pub.publisher_name;

CREATE OR REPLACE VIEW v_recommend_candidates AS
SELECT
    g.game_id,
    g.title,
    ge.genre_name,
    ta.tag_name,
    g.review_score,
    g.price,
    g.discount,
    MIN(f.rank_num) AS best_rank,
    ROUND(LEAST(100, 92 - MIN(f.rank_num) * 1.2 + g.discount * 0.15 + CASE WHEN g.price = 0 THEN 4 ELSE 0 END), 2) AS recommend_score
FROM dim_game g
LEFT JOIN bridge_game_genre bg ON bg.game_id = g.game_id
LEFT JOIN dim_genre ge ON ge.genre_id = bg.genre_id
LEFT JOIN bridge_game_tag bt ON bt.game_id = g.game_id
LEFT JOIN dim_tag ta ON ta.tag_id = bt.tag_id
LEFT JOIN fact_region_sales f ON f.game_id = g.game_id
GROUP BY g.game_id, g.title, ge.genre_name, ta.tag_name, g.review_score, g.price, g.discount
HAVING recommend_score >= 70;

