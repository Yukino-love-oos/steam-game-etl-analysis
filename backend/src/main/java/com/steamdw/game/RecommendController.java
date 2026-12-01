package com.steamdw.game;

import com.steamdw.common.ApiResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/recommend")
public class RecommendController {

    private final JdbcTemplate jdbc;

    public RecommendController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping
    public ApiResponse<List<Map<String, Object>>> recommend(@RequestParam(required = false) Long gameId,
                                                            @RequestParam(defaultValue = "10") int size) {
        int safeSize = Math.min(Math.max(size, 1), 30);
        List<Long> genres = gameId == null ? List.of()
                : jdbc.queryForList("SELECT genre_id FROM bridge_game_genre WHERE game_id=?", Long.class, gameId);
        List<Long> tags = gameId == null ? List.of()
                : jdbc.queryForList("SELECT tag_id FROM bridge_game_tag WHERE game_id=?", Long.class, gameId);
        if (genres.isEmpty() && tags.isEmpty()) {
            return ApiResponse.ok(jdbc.queryForList("""
                    SELECT g.game_id AS gameId, g.title, g.price,
                           COALESCE(v.positive_rate, g.review_score) AS reviewScore,
                           COALESCE(v.review_count, g.review_count) AS reviewCount,
                           g.short_description AS shortDescription
                    FROM dim_game g
                    LEFT JOIN (
                        SELECT game_id, COUNT(*) AS review_count,
                               ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                        FROM fact_review WHERE data_origin='crawled' GROUP BY game_id
                    ) v ON v.game_id = g.game_id
                    ORDER BY COALESCE(v.review_count, 0) DESC, g.review_score DESC
                    LIMIT ?
                    """, safeSize));
        }

        StringBuilder sql = new StringBuilder("""
                SELECT g.game_id AS gameId, g.title, g.price,
                       COALESCE(v.positive_rate, g.review_score) AS reviewScore,
                       COALESCE(v.review_count, g.review_count) AS reviewCount,
                       g.short_description AS shortDescription,
                       (COALESCE(gg.shared_genres,0)*2 + COALESCE(tt.shared_tags,0)) AS matchScore
                FROM dim_game g
                LEFT JOIN (
                    SELECT game_id, COUNT(*) AS review_count,
                           ROUND(AVG(voted_up) * 100, 1) AS positive_rate
                    FROM fact_review WHERE data_origin='crawled' GROUP BY game_id
                ) v ON v.game_id = g.game_id
                LEFT JOIN (
                    SELECT bg.game_id, COUNT(*) AS shared_genres
                    FROM bridge_game_genre bg WHERE bg.genre_id IN (%s)
                    GROUP BY bg.game_id
                ) gg ON gg.game_id = g.game_id
                LEFT JOIN (
                    SELECT bt.game_id, COUNT(*) AS shared_tags
                    FROM bridge_game_tag bt WHERE bt.tag_id IN (%s)
                    GROUP BY bt.game_id
                ) tt ON tt.game_id = g.game_id
                WHERE g.game_id <> ?
                  AND (gg.shared_genres IS NOT NULL OR tt.shared_tags IS NOT NULL)
                ORDER BY matchScore DESC, COALESCE(v.review_count, 0) DESC
                LIMIT ?
                """);
        List<Object> args = new ArrayList<>();
        String genrePlaceholders = String.join(",", genres.stream().map(x -> "?").toList());
        String tagPlaceholders = String.join(",", tags.stream().map(x -> "?").toList());
        args.addAll(genres);
        args.addAll(tags);
        args.add(gameId);
        args.add(safeSize);
        String formatted = sql.toString().formatted(
                genrePlaceholders.isEmpty() ? "NULL" : genrePlaceholders,
                tagPlaceholders.isEmpty() ? "NULL" : tagPlaceholders);
        return ApiResponse.ok(jdbc.queryForList(formatted, args.toArray()));
    }
}
