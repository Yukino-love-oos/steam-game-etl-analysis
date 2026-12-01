package com.steamdw.analysis;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.steamdw.common.ApiResponse;
import com.steamdw.common.RedisClient;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/analysis")
public class AnalysisController {

    private static final String KEY_OVERVIEW = "steam:analysis:overview:v1";
    private static final String KEY_GENRES = "steam:analysis:genres:v1";

    private final JdbcTemplate jdbc;
    private final RedisClient redis;
    private final ObjectMapper mapper;

    public AnalysisController(JdbcTemplate jdbc, RedisClient redis, ObjectMapper mapper) {
        this.jdbc = jdbc;
        this.redis = redis;
        this.mapper = mapper;
    }

    @GetMapping("/overview")
    public ApiResponse<Map<String, Object>> overview() {
        String cached = redis.get(KEY_OVERVIEW);
        if (cached != null) {
            try {
                return ApiResponse.ok(mapper.readValue(cached, Map.class));
            } catch (Exception ignored) {
                // 缓存解析失败则回源
            }
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("games", jdbc.queryForObject("SELECT COUNT(*) FROM dim_game", Long.class));
        result.put("reviews", jdbc.queryForObject("SELECT COUNT(*) FROM fact_review", Long.class));
        result.put("sales", jdbc.queryForObject("SELECT COUNT(*) FROM fact_region_sales", Long.class));
        result.put("avgPrice", jdbc.queryForObject("SELECT ROUND(AVG(price),2) FROM dim_game", Double.class));
        result.put("positiveRate", jdbc.queryForObject(
                "SELECT ROUND(AVG(voted_up)*100,1) FROM fact_review", Double.class));
        try {
            redis.setex(KEY_OVERVIEW, 30, mapper.writeValueAsString(result));
        } catch (Exception ignored) {
            // 缓存写失败不影响主流程
        }
        return ApiResponse.ok(result);
    }

    @GetMapping("/genres")
    public ApiResponse<List<Map<String, Object>>> genres() {
        String cached = redis.get(KEY_GENRES);
        if (cached != null) {
            try {
                return ApiResponse.ok(mapper.readValue(cached, List.class));
            } catch (Exception ignored) {
            }
        }
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT ge.genre_id AS genreId, ge.genre_name AS genreName,
                       COUNT(DISTINCT bg.game_id) AS gameCount,
                       ROUND(AVG(COALESCE(v.positive_rate, g.review_score)), 2) AS avgScore,
                       ROUND(AVG(g.price), 2) AS avgPrice
                FROM dim_genre ge
                JOIN bridge_game_genre bg ON bg.genre_id = ge.genre_id
                JOIN dim_game g ON g.game_id = bg.game_id
                LEFT JOIN (
                    SELECT game_id, ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review GROUP BY game_id
                ) v ON v.game_id = g.game_id
                GROUP BY ge.genre_id, ge.genre_name
                ORDER BY gameCount DESC, avgScore DESC
                LIMIT 20
                """);
        try {
            redis.setex(KEY_GENRES, 60, mapper.writeValueAsString(rows));
        } catch (Exception ignored) {
        }
        return ApiResponse.ok(rows);
    }

    @GetMapping("/tags")
    public ApiResponse<List<Map<String, Object>>> tags() {
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT t.tag_id AS tagId, t.tag_name AS tagName,
                       COUNT(DISTINCT bt.game_id) AS gameCount,
                       ROUND(AVG(bt.weight), 2) AS avgWeight
                FROM dim_tag t
                JOIN bridge_game_tag bt ON bt.tag_id = t.tag_id
                GROUP BY t.tag_id, t.tag_name
                ORDER BY gameCount DESC, avgWeight DESC
                LIMIT 30
                """));
    }

    @GetMapping("/price-bands")
    public ApiResponse<List<Map<String, Object>>> priceBands() {
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT CASE
                         WHEN g.price = 0 THEN '免费'
                         WHEN g.price < 50 THEN '0-50'
                         WHEN g.price < 100 THEN '50-100'
                         WHEN g.price < 200 THEN '100-200'
                         ELSE '200+'
                       END AS band,
                       COUNT(*) AS gameCount,
                       ROUND(AVG(COALESCE(v.positive_rate, g.review_score)), 2) AS avgScore
                FROM dim_game g
                LEFT JOIN (
                    SELECT game_id, ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review GROUP BY game_id
                ) v ON v.game_id = g.game_id
                GROUP BY band
                ORDER BY MIN(g.price)
                """));
    }

    @GetMapping("/review-trend")
    public ApiResponse<List<Map<String, Object>>> reviewTrend(@RequestParam(defaultValue = "30") int days) {
        int safeDays = Math.min(Math.max(days, 7), 90);
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT date_id AS dateId, COUNT(*) AS reviewCount,
                       SUM(CASE WHEN voted_up=1 THEN 1 ELSE 0 END) AS positiveCount
                FROM fact_review
                WHERE date_id >= (SELECT MAX(date_id) - ? FROM fact_review)
                GROUP BY date_id
                ORDER BY date_id
                """, safeDays));
    }

    @GetMapping("/languages")
    public ApiResponse<List<Map<String, Object>>> languages() {
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT language, COUNT(*) AS reviewCount,
                       ROUND(AVG(voted_up)*100, 1) AS positiveRate
                FROM fact_review
                GROUP BY language
                ORDER BY reviewCount DESC
                LIMIT 15
                """));
    }
}
