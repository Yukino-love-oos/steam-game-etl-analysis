-- 04_create_metadata.sql
-- 文件监控与 ETL 批次日志

USE steam_metadata;

CREATE TABLE IF NOT EXISTS file_monitor (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    file_name VARCHAR(255) NOT NULL,
    file_path VARCHAR(500) NULL,
    file_size BIGINT UNSIGNED NULL,
    file_mtime DATETIME NULL,
    file_hash CHAR(64) NULL,
    process_lines INT NOT NULL DEFAULT 0,
    process_time DATETIME NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    batch_id VARCHAR(64) NULL,
    message TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uk_file_monitor_name (file_name),
    KEY idx_file_monitor_status (status),
    KEY idx_file_monitor_batch (batch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS etl_log (
    batch_id VARCHAR(64) NOT NULL,
    module VARCHAR(50) NOT NULL,
    start_time DATETIME NOT NULL,
    end_time DATETIME NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    processed_files INT NOT NULL DEFAULT 0,
    processed_rows INT NOT NULL DEFAULT 0,
    message TEXT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (batch_id),
    KEY idx_etl_log_module (module),
    KEY idx_etl_log_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
