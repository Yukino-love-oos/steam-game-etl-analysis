package com.steamdw.player;

import com.steamdw.common.ApiResponse;
import jakarta.servlet.http.HttpSession;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/collection")
public class CollectionController {

    private final JdbcTemplate jdbc;

    public CollectionController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    private Long currentUserId(HttpSession session) {
        Object value = session.getAttribute("userId");
        return value instanceof Number ? ((Number) value).longValue() : null;
    }

    @GetMapping
    public ApiResponse<List<Map<String, Object>>> list(HttpSession session) {
        Long userId = currentUserId(session);
        if (userId == null) {
            return ApiResponse.error(401, "请先登录");
        }
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT c.game_id AS gameId, g.title, g.price,
                       COALESCE(v.positive_rate, g.review_score, 0) AS reviewScore,
                       c.note, c.created_at AS createdAt
                FROM user_collection c
                JOIN dim_game g ON g.game_id = c.game_id
                LEFT JOIN (
                    SELECT game_id, ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review WHERE data_origin='crawled' GROUP BY game_id
                ) v ON v.game_id = c.game_id
                WHERE c.user_id=?
                ORDER BY c.created_at DESC
                """, userId));
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> add(@RequestBody Map<String, Object> body, HttpSession session) {
        Long userId = currentUserId(session);
        if (userId == null) {
            return ApiResponse.error(401, "请先登录");
        }
        Object raw = body.get("gameId");
        Long gameId = null;
        if (raw instanceof Number) {
            gameId = ((Number) raw).longValue();
        } else if (raw != null && !String.valueOf(raw).isBlank()) {
            try {
                gameId = Long.parseLong(String.valueOf(raw).trim());
            } catch (NumberFormatException ignored) {
                gameId = null;
            }
        }
        if (gameId == null) {
            return ApiResponse.error(400, "缺少 gameId");
        }
        String note = body.get("note") == null ? null : String.valueOf(body.get("note"));
        int inserted = jdbc.update("INSERT IGNORE INTO user_collection(user_id, game_id, note) VALUES(?,?,?)",
                userId, gameId, note);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("gameId", gameId);
        result.put("added", inserted > 0);
        return ApiResponse.ok(result);
    }

    @DeleteMapping("/{gameId}")
    public ApiResponse<Void> remove(@PathVariable long gameId, HttpSession session) {
        Long userId = currentUserId(session);
        if (userId == null) {
            return ApiResponse.error(401, "请先登录");
        }
        jdbc.update("DELETE FROM user_collection WHERE user_id=? AND game_id=?", userId, gameId);
        return ApiResponse.ok();
    }
}
