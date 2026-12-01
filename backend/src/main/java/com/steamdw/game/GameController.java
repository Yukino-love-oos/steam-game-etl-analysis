package com.steamdw.game;

import com.steamdw.common.ApiResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class GameController {

    private final JdbcTemplate jdbc;

    public GameController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping("/games")
    public ApiResponse<Map<String, Object>> games(@RequestParam(defaultValue = "") String keyword,
                                                  @RequestParam(required = false) Integer genreId,
                                                  @RequestParam(defaultValue = "1") int page,
                                                  @RequestParam(defaultValue = "12") int size) {
        int safeSize = Math.min(Math.max(size, 1), 50);
        int safePage = Math.max(page, 1);
        StringBuilder where = new StringBuilder(" WHERE 1=1 ");
        List<Object> args = new ArrayList<>();
        if (keyword != null && !keyword.isBlank()) {
            where.append(" AND g.title LIKE ? ");
            args.add("%" + keyword.trim() + "%");
        }
        if (genreId != null) {
            where.append(" AND EXISTS (SELECT 1 FROM bridge_game_genre bg WHERE bg.game_id=g.game_id AND bg.genre_id=?) ");
            args.add(genreId);
        }

        Integer total = jdbc.queryForObject(
                "SELECT COUNT(*) FROM dim_game g " + where, Integer.class, args.toArray());

        List<Object> pageArgs = new ArrayList<>(args);
        pageArgs.add(safeSize);
        pageArgs.add((safePage - 1) * safeSize);
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT g.game_id AS gameId, g.app_id AS appId, g.title, g.type,
                       g.release_date AS releaseDate, g.price, g.currency, g.discount,
                       COALESCE(v.review_count, 0) AS reviewCount,
                       COALESCE(v.positive_rate, 0) AS reviewScore,
                       g.metascore, g.short_description AS shortDescription,
                       d.developer_name AS developer
                FROM dim_game g
                LEFT JOIN dim_developer d ON d.developer_id = g.developer_id
                LEFT JOIN (
                    SELECT game_id, COUNT(*) AS review_count,
                           ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review GROUP BY game_id
                ) v ON v.game_id = g.game_id
                """ + where + " ORDER BY COALESCE(v.review_count, 0) DESC, g.game_id LIMIT ? OFFSET ?", pageArgs.toArray());

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("total", total);
        result.put("page", safePage);
        result.put("size", safeSize);
        result.put("items", rows);
        return ApiResponse.ok(result);
    }

    @GetMapping("/games/{gameId}")
    public ApiResponse<Map<String, Object>> detail(@PathVariable long gameId) {
        List<Map<String, Object>> games = jdbc.queryForList("""
                SELECT g.game_id AS gameId, g.app_id AS appId, g.title, g.type,
                       g.release_date AS releaseDate, g.price, g.currency, g.discount,
                       COALESCE(v.review_score, g.review_score) AS reviewScore,
                       COALESCE(v.review_count, g.review_count) AS reviewCount,
                       g.metascore, g.platforms, g.short_description AS shortDescription,
                       g.source_url AS sourceUrl, d.developer_name AS developer,
                       p.publisher_name AS publisher
                FROM dim_game g
                LEFT JOIN dim_developer d ON d.developer_id = g.developer_id
                LEFT JOIN dim_publisher p ON p.publisher_id = g.publisher_id
                LEFT JOIN (
                    SELECT game_id, COUNT(*) AS review_count,
                           ROUND(AVG(voted_up) * 100, 1) AS review_score
                    FROM fact_review WHERE data_origin='crawled' GROUP BY game_id
                ) v ON v.game_id = g.game_id
                WHERE g.game_id=?
                """, gameId);
        if (games.isEmpty()) {
            return ApiResponse.error(404, "游戏不存在");
        }
        Map<String, Object> game = games.get(0);
        game.put("genres", jdbc.queryForList("""
                SELECT ge.genre_id AS genreId, ge.genre_name AS genreName
                FROM bridge_game_genre bg JOIN dim_genre ge ON ge.genre_id=bg.genre_id
                WHERE bg.game_id=? ORDER BY ge.genre_name
                """, gameId));
        game.put("tags", jdbc.queryForList("""
                SELECT t.tag_id AS tagId, t.tag_name AS tagName, bg.weight
                FROM bridge_game_tag bg JOIN dim_tag t ON t.tag_id=bg.tag_id
                WHERE bg.game_id=? ORDER BY bg.weight DESC, t.tag_name LIMIT 20
                """, gameId));
        game.put("reviewSummary", jdbc.queryForList("""
                SELECT COUNT(*) AS reviewCount,
                       SUM(CASE WHEN voted_up=1 THEN 1 ELSE 0 END) AS positive,
                       ROUND(AVG(voted_up)*100, 1) AS positiveRate
                FROM fact_review WHERE game_id=? AND data_origin='crawled'
                """, gameId));
        return ApiResponse.ok(game);
    }

    @GetMapping("/rankings")
    public ApiResponse<List<Map<String, Object>>> rankings(@RequestParam(defaultValue = "CN") String region) {
        List<Map<String, Object>> rows = jdbc.queryForList("""
                SELECT r.rank_num AS rankNum, g.game_id AS gameId, g.title,
                       r.price, r.discount,
                       COALESCE(v.review_count, 0) AS heatValue,
                       COALESCE(v.positive_rate, 0) AS reviewScore,
                       r.date_id AS dateId,
                       d.region_code AS regionCode, d.region_name AS regionName
                FROM fact_region_sales r
                JOIN dim_game g ON g.game_id = r.game_id
                JOIN dim_region d ON d.region_id = r.region_id
                LEFT JOIN (
                    SELECT game_id, COUNT(*) AS review_count,
                           ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review GROUP BY game_id
                ) v ON v.game_id = g.game_id
                WHERE d.region_code = ?
                ORDER BY r.rank_num ASC
                LIMIT 50
                """, region);
        return ApiResponse.ok(rows);
    }
}
