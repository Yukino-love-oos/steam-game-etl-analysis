package com.steamdw.game;

import com.steamdw.common.ApiResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api/reviews")
public class ReviewController {

    private final JdbcTemplate jdbc;

    public ReviewController(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping
    public ApiResponse<Map<String, Object>> list(@RequestParam Long gameId,
                                                 @RequestParam(defaultValue = "1") int page,
                                                 @RequestParam(defaultValue = "20") int size,
                                                 @RequestParam(required = false) String origin) {
        int safeSize = Math.min(Math.max(size, 1), 100);
        int safePage = Math.max(page, 1);
        boolean all = "all".equalsIgnoreCase(origin);
        String cond = all ? "" : " AND data_origin='crawled'";
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM fact_review WHERE game_id=?" + cond, Long.class, gameId);
        String sql = "SELECT review_id AS reviewId, voted_up AS votedUp, votes_up AS votesUp, "
                + "playtime, language, review_length AS reviewLength, "
                + "review_text AS reviewText, date_id AS dateId, data_origin AS dataOrigin "
                + "FROM fact_review WHERE game_id=?" + cond
                + " ORDER BY date_id DESC, review_id LIMIT ? OFFSET ?";
        List<Map<String, Object>> rows = jdbc.queryForList(sql, gameId, safeSize, (safePage - 1) * safeSize);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("total", total);
        result.put("page", safePage);
        result.put("size", safeSize);
        result.put("items", rows);
        return ApiResponse.ok(result);
    }
}
