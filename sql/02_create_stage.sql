-- 02_create_stage.sql
-- Kettle 与 PyMySQL 使用的暂存层，保留原始文本字段，便于展示类型转换过程

USE steam_stage;

CREATE TABLE IF NOT EXISTS raw_game_master (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NULL,
    type VARCHAR(50) NULL,
    release_date_text VARCHAR(50) NULL,
    price_text VARCHAR(50) NULL,
    discount_text VARCHAR(50) NULL,
    review_score_text VARCHAR(50) NULL,
    review_count_text VARCHAR(50) NULL,
    metascore_text VARCHAR(50) NULL,
    platforms_text VARCHAR(100) NULL,
    genres_text TEXT NULL,
    tags_text TEXT NULL,
    developers_text TEXT NULL,
    publishers_text TEXT NULL,
    short_description TEXT NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    UNIQUE KEY uk_raw_game_app_batch (app_id, batch_id),
    KEY idx_raw_game_app (app_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS excel_game_master (
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NULL,
    type VARCHAR(50) NULL,
    release_date DATE NULL,
    price DECIMAL(10,2) NULL,
    discount INT NULL,
    review_score DECIMAL(5,2) NULL,
    review_count INT NULL,
    metascore INT NULL,
    platforms VARCHAR(100) NULL,
    short_description TEXT NULL,
    developer_name VARCHAR(255) NULL,
    publisher_name VARCHAR(255) NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NULL,
    PRIMARY KEY (app_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS raw_region_sales (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NULL,
    region_code VARCHAR(10) NOT NULL,
    rank_text VARCHAR(20) NULL,
    price_text VARCHAR(50) NULL,
    price_value_text VARCHAR(50) NULL,
    rank_change_text VARCHAR(20) NULL,
    heat_value_text VARCHAR(20) NULL,
    snapshot_date DATE NOT NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NOT NULL DEFAULT '',
    PRIMARY KEY (id),
    UNIQUE KEY uk_raw_region_app_region_date (app_id, region_code, snapshot_date),
    KEY idx_raw_region_region_date (region_code, snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS clean_region_sales (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NULL,
    region_code VARCHAR(10) NOT NULL,
    rank_num INT NULL,
    price DECIMAL(10,2) NULL,
    price_value DECIMAL(10,2) NULL,
    rank_change INT NULL,
    heat_value INT NULL,
    snapshot_date DATE NOT NULL,
    batch_id VARCHAR(64) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_clean_region_app_region_date (app_id, region_code, snapshot_date),
    KEY idx_clean_region_region_date (region_code, snapshot_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS raw_review (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    review_id VARCHAR(64) NOT NULL,
    app_id INT UNSIGNED NOT NULL,
    language VARCHAR(30) NULL,
    voted_up_text VARCHAR(10) NULL,
    votes_up_text VARCHAR(20) NULL,
    playtime_text VARCHAR(20) NULL,
    review_text TEXT NULL,
    review_date DATETIME NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NULL,
    PRIMARY KEY (id),
    UNIQUE KEY uk_raw_review_review_id (review_id),
    KEY idx_raw_review_app (app_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS clean_review (
    review_id VARCHAR(64) NOT NULL,
    app_id INT UNSIGNED NOT NULL,
    language VARCHAR(30) NULL,
    voted_up TINYINT(1) NOT NULL DEFAULT 0,
    votes_up INT NOT NULL DEFAULT 0,
    playtime INT NOT NULL DEFAULT 0,
    review_length INT NOT NULL DEFAULT 0,
    review_date DATETIME NULL,
    batch_id VARCHAR(64) NULL,
    PRIMARY KEY (review_id),
    KEY idx_clean_review_app (app_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Kettle MySQL→MySQL 实验的目标表：带价格带/折扣带的清洗副本
CREATE TABLE IF NOT EXISTS clean_game_master (
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NULL,
    type VARCHAR(50) NULL,
    release_date DATE NULL,
    price DECIMAL(10,2) NULL,
    discount INT NULL,
    review_score DECIMAL(5,2) NULL,
    review_count INT NULL,
    metascore INT NULL,
    platforms VARCHAR(100) NULL,
    short_description TEXT NULL,
    developer_name VARCHAR(255) NULL,
    publisher_name VARCHAR(255) NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NULL,
    price_band VARCHAR(20) NULL,
    discount_band VARCHAR(20) NULL,
    etl_time DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (app_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

