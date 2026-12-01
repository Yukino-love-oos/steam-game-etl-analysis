package com.steamdw.admin;

import com.steamdw.auth.AuthService;
import com.steamdw.common.ApiResponse;
import com.steamdw.common.RedisClient;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/admin")
public class AdminController {

    private final JdbcTemplate jdbc;
    private final AuthService authService;
    private final RedisClient redis;

    public AdminController(JdbcTemplate jdbc, AuthService authService, RedisClient redis) {
        this.jdbc = jdbc;
        this.authService = authService;
        this.redis = redis;
    }

    @DeleteMapping("/cache")
    public ApiResponse<Map<String, Object>> clearCache() {
        redis.del("steam:analysis:overview:v1");
        redis.del("steam:analysis:genres:v1");
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("cleared", true);
        return ApiResponse.ok(result);
    }

    @GetMapping("/stats")
    public ApiResponse<Map<String, Object>> stats() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("dimGame", jdbc.queryForObject("SELECT COUNT(*) FROM dim_game", Long.class));
        result.put("factReview", jdbc.queryForObject("SELECT COUNT(*) FROM fact_review", Long.class));
        result.put("factRegionSales", jdbc.queryForObject("SELECT COUNT(*) FROM fact_region_sales", Long.class));
        result.put("bridgeGenre", jdbc.queryForObject("SELECT COUNT(*) FROM bridge_game_genre", Long.class));
        result.put("bridgeTag", jdbc.queryForObject("SELECT COUNT(*) FROM bridge_game_tag", Long.class));
        result.put("users", jdbc.queryForObject("SELECT COUNT(*) FROM app_user", Long.class));
        result.put("collections", jdbc.queryForObject("SELECT COUNT(*) FROM user_collection", Long.class));
        result.put("reviewCrawled", jdbc.queryForObject(
                "SELECT COUNT(*) FROM fact_review WHERE data_origin='crawled'", Long.class));
        result.put("reviewExpanded", jdbc.queryForObject(
                "SELECT COUNT(*) FROM fact_review WHERE data_origin='expanded'", Long.class));
        result.put("reviewGames", jdbc.queryForObject(
                "SELECT COUNT(DISTINCT game_id) FROM fact_review WHERE data_origin='crawled'", Long.class));
        return ApiResponse.ok(result);
    }

    @GetMapping("/tables")
    public ApiResponse<List<Map<String, Object>>> tables() {
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT table_name AS tableName, engine AS engine, table_rows AS approxRows,
                       ROUND(data_length/1024/1024, 1) AS dataMb,
                       ROUND(index_length/1024/1024, 1) AS indexMb
                FROM information_schema.tables
                WHERE table_schema='steam_dw' AND table_type='BASE TABLE'
                ORDER BY table_rows DESC
                """);
        for (Map<String, Object> row : rows) {
            String name = String.valueOf(row.get("tableName"));
            if (name.matches("[A-Za-z0-9_]+")) {
                row.put("exactRows", jdbc.queryForObject("SELECT COUNT(*) FROM `" + name + "`", Long.class));
            }
        }
        return ApiResponse.ok(rows);
    }

    @GetMapping("/users")
    public ApiResponse<List<Map<String, Object>>> users() {
        return ApiResponse.ok(authService.listUsers());
    }

    @PutMapping("/users/{userId}/role")
    public ApiResponse<Void> changeRole(@PathVariable long userId, @RequestBody Map<String, String> body) {
        String role = body.get("role");
        try {
            authService.changeRole(userId, role);
            return ApiResponse.ok();
        } catch (IllegalArgumentException e) {
            return ApiResponse.error(400, e.getMessage());
        }
    }
}
