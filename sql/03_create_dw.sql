-- 03_create_dw.sql
-- 星型模型：7 个维度、2 个事实、2 个桥接

USE steam_dw;

CREATE TABLE IF NOT EXISTS dim_genre (
    genre_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    genre_name VARCHAR(100) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (genre_id),
    UNIQUE KEY uk_dim_genre_name (genre_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_tag (
    tag_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    tag_name VARCHAR(100) NOT NULL,
    category VARCHAR(50) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (tag_id),
    UNIQUE KEY uk_dim_tag_name (tag_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_developer (
    developer_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    developer_name VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (developer_id),
    UNIQUE KEY uk_dim_developer_name (developer_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_publisher (
    publisher_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    publisher_name VARCHAR(255) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (publisher_id),
    UNIQUE KEY uk_dim_publisher_name (publisher_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_region (
    region_id INT UNSIGNED NOT NULL AUTO_INCREMENT,
    region_code VARCHAR(10) NOT NULL,
    region_name VARCHAR(50) NOT NULL,
    currency CHAR(3) NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (region_id),
    UNIQUE KEY uk_dim_region_code (region_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_date (
    date_id INT UNSIGNED NOT NULL,
    date DATE NOT NULL,
    year SMALLINT UNSIGNED NOT NULL,
    month TINYINT UNSIGNED NOT NULL,
    day TINYINT UNSIGNED NOT NULL,
    week TINYINT UNSIGNED NOT NULL,
    quarter TINYINT UNSIGNED NOT NULL,
    PRIMARY KEY (date_id),
    UNIQUE KEY uk_dim_date_date (date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS dim_game (
    game_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    app_id INT UNSIGNED NOT NULL,
    title VARCHAR(255) NOT NULL,
    type VARCHAR(50) NULL,
    release_date DATE NULL,
    price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    currency CHAR(3) NOT NULL DEFAULT 'CNY',
    discount INT NOT NULL DEFAULT 0,
    review_score DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    review_count INT NOT NULL DEFAULT 0,
    metascore INT NULL,
    platforms VARCHAR(100) NULL,
    short_description TEXT NULL,
    developer_id BIGINT UNSIGNED NULL,
    publisher_id BIGINT UNSIGNED NULL,
    source_url VARCHAR(500) NULL,
    crawl_time DATETIME NULL,
    batch_id VARCHAR(64) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (game_id),
    UNIQUE KEY uk_dim_game_app_id (app_id),
    KEY idx_dim_game_title (title),
    KEY idx_dim_game_release_date (release_date),
    KEY idx_dim_game_developer (developer_id),
    KEY idx_dim_game_publisher (publisher_id),
    CONSTRAINT fk_dim_game_developer FOREIGN KEY (developer_id)
        REFERENCES dim_developer (developer_id) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_dim_game_publisher FOREIGN KEY (publisher_id)
        REFERENCES dim_publisher (publisher_id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS bridge_game_genre (
    game_id BIGINT UNSIGNED NOT NULL,
    genre_id INT UNSIGNED NOT NULL,
    PRIMARY KEY (game_id, genre_id),
    KEY idx_bridge_genre_genre (genre_id),
    CONSTRAINT fk_bridge_genre_game FOREIGN KEY (game_id)
        REFERENCES dim_game (game_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_bridge_genre_genre FOREIGN KEY (genre_id)
        REFERENCES dim_genre (genre_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS bridge_game_tag (
    game_id BIGINT UNSIGNED NOT NULL,
    tag_id INT UNSIGNED NOT NULL,
    weight DECIMAL(5,2) NOT NULL DEFAULT 1.00,
    PRIMARY KEY (game_id, tag_id),
    KEY idx_bridge_tag_tag (tag_id),
    CONSTRAINT fk_bridge_tag_game FOREIGN KEY (game_id)
        REFERENCES dim_game (game_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_bridge_tag_tag FOREIGN KEY (tag_id)
        REFERENCES dim_tag (tag_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS fact_region_sales (
    sales_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    game_id BIGINT UNSIGNED NOT NULL,
    region_id INT UNSIGNED NOT NULL,
    date_id INT UNSIGNED NOT NULL,
    rank_num INT NULL,
    price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    discount INT NOT NULL DEFAULT 0,
    rank_change INT NULL,
    heat_value INT NULL,
    review_score DECIMAL(5,2) NULL,
    source_url VARCHAR(500) NULL,
    batch_id VARCHAR(64) NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (sales_id),
    UNIQUE KEY uk_fact_region_game_region_date (game_id, region_id, date_id),
    KEY idx_fact_region_region_date (region_id, date_id),
    KEY idx_fact_region_game (game_id),
    CONSTRAINT fk_fact_region_game FOREIGN KEY (game_id)
        REFERENCES dim_game (game_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_fact_region_region FOREIGN KEY (region_id)
        REFERENCES dim_region (region_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    CONSTRAINT fk_fact_region_date FOREIGN KEY (date_id)
        REFERENCES dim_date (date_id) ON DELETE RESTRICT ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS fact_review (
    review_id VARCHAR(64) NOT NULL,
    game_id BIGINT UNSIGNED NOT NULL,
    region_id INT UNSIGNED NULL,
    date_id INT UNSIGNED NULL,
    voted_up TINYINT(1) NOT NULL DEFAULT 0,
    votes_up INT NOT NULL DEFAULT 0,
    playtime INT NOT NULL DEFAULT 0,
    language VARCHAR(30) NULL,
    review_length INT NOT NULL DEFAULT 0,
    review_text TEXT NULL,
    source_url VARCHAR(500) NULL,
    batch_id VARCHAR(64) NULL,
    data_origin VARCHAR(20) NOT NULL DEFAULT 'crawled',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (review_id),
    KEY idx_fact_review_game_date (game_id, date_id),
    KEY idx_fact_review_language (language),
    KEY idx_fact_review_origin (data_origin),
    CONSTRAINT fk_fact_review_game FOREIGN KEY (game_id)
        REFERENCES dim_game (game_id) ON DELETE CASCADE ON UPDATE CASCADE,
    CONSTRAINT fk_fact_review_region FOREIGN KEY (region_id)
        REFERENCES dim_region (region_id) ON DELETE SET NULL ON UPDATE CASCADE,
    CONSTRAINT fk_fact_review_date FOREIGN KEY (date_id)
        REFERENCES dim_date (date_id) ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
