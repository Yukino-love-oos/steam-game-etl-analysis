-- 01_create_databases.sql
-- 三个库：stage 暂存层、dw 数仓层、metadata 元数据层

CREATE DATABASE IF NOT EXISTS steam_stage
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

CREATE DATABASE IF NOT EXISTS steam_dw
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

CREATE DATABASE IF NOT EXISTS steam_metadata
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;
