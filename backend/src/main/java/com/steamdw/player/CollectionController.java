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

    @GetMapping
    public ApiResponse<List<Map<String, Object>>> list(HttpSession session) {
        long userId = (long) session.getAttribute("userId");
        return ApiResponse.ok(jdbc.queryForList("""
                SELECT c.game_id AS gameId, g.title, g.price, g.review_score AS reviewScore,
                       c.note, c.created_at AS createdAt
                FROM user_collection c JOIN dim_game g ON g.game_id = c.game_id
                WHERE c.user_id=?
                ORDER BY c.created_at DESC
                """, userId));
    }

    @PostMapping
    public ApiResponse<Map<String, Object>> add(@RequestBody Map<String, Object> body, HttpSession session) {
        long userId = (long) session.getAttribute("userId");
        Number gameId = (Number) body.get("gameId");
        if (gameId == null) {
            return ApiResponse.error(400, "缺少 gameId");
        }
        String note = body.get("note") == null ? null : String.valueOf(body.get("note"));
        jdbc.update("INSERT IGNORE INTO user_collection(user_id, game_id, note) VALUES(?,?,?)",
                userId, gameId.longValue(), note);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("gameId", gameId.longValue());
        result.put("added", true);
        return ApiResponse.ok(result);
    }

    @DeleteMapping("/{gameId}")
    public ApiResponse<Void> remove(@PathVariable long gameId, HttpSession session) {
        long userId = (long) session.getAttribute("userId");
        jdbc.update("DELETE FROM user_collection WHERE user_id=? AND game_id=?", userId, gameId);
        return ApiResponse.ok();
    }
}
