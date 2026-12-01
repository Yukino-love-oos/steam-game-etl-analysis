package com.steamdw.config;

import com.steamdw.common.ApiResponse;
import com.steamdw.common.RedisClient;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;

import javax.sql.DataSource;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
public class SystemController {

    private final JdbcTemplate master;
    private final JdbcTemplate slave;
    private final RedisClient redis;

    public SystemController(JdbcTemplate jdbcTemplate,
                            @Qualifier("slaveDataSource") DataSource slaveDataSource,
                            RedisClient redis) {
        this.master = jdbcTemplate;
        this.slave = new JdbcTemplate(slaveDataSource);
        this.redis = redis;
    }

    @GetMapping("/api/health")
    public ApiResponse<Map<String, Object>> health() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("status", "ok");
        result.put("games", master.queryForObject("SELECT COUNT(*) FROM dim_game", Long.class));
        result.put("reviews", master.queryForObject("SELECT COUNT(*) FROM fact_review", Long.class));
        result.put("redis", redis.ping() ? "up" : "down");
        try {
            List<Map<String, Object>> status = slave.queryForList("SHOW REPLICA STATUS");
            if (!status.isEmpty()) {
                Map<String, Object> rep = new LinkedHashMap<>();
                rep.put("ioRunning", status.get(0).get("Replica_IO_Running"));
                rep.put("sqlRunning", status.get(0).get("Replica_SQL_Running"));
                rep.put("secondsBehind", status.get(0).get("Seconds_Behind_Source"));
                result.put("replication", rep);
            }
        } catch (Exception e) {
            result.put("replication", Map.of("error", String.valueOf(e.getMessage())));
        }
        return ApiResponse.ok(result);
    }

    @GetMapping("/api/system/db")
    public ApiResponse<Map<String, Object>> db() {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("redis", Map.of("address", redis.info(), "status", redis.ping() ? "up" : "down"));
        result.put("master", master.queryForMap("SELECT @@port AS port, @@server_id AS serverId, @@read_only AS readOnly"));
        Map<String, Object> slaveInfo = slave.queryForMap("SELECT @@port AS port, @@server_id AS serverId, @@read_only AS readOnly");
        result.put("slave", slaveInfo);
        List<Map<String, Object>> status = slave.queryForList("SHOW REPLICA STATUS");
        if (status.isEmpty()) {
            result.put("replication", Map.of("configured", false));
        } else {
            Map<String, Object> rep = new LinkedHashMap<>();
            Map<String, Object> row = status.get(0);
            rep.put("configured", true);
            rep.put("ioRunning", row.get("Replica_IO_Running"));
            rep.put("sqlRunning", row.get("Replica_SQL_Running"));
            rep.put("secondsBehind", row.get("Seconds_Behind_Source"));
            rep.put("lastError", row.get("Last_Error"));
            rep.put("sourceHost", row.get("Source_Host"));
            rep.put("sourcePort", row.get("Source_Port"));
            result.put("replication", rep);
        }
        return ApiResponse.ok(result);
    }
}
