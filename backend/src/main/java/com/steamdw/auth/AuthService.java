package com.steamdw.auth;

import com.steamdw.common.ReadWriteContext;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 认证与角色服务。表结构随应用启动自动创建，保证新机器 clone 后无需手工建表。
 */
@Service
public class AuthService implements ApplicationRunner {

    private final JdbcTemplate jdbc;

    public AuthService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    @Override
    public void run(ApplicationArguments args) {
        ReadWriteContext.setReadOnly(false);
        try {
            initSchema();
            seed();
        } finally {
            ReadWriteContext.clear();
        }
    }

    private void initSchema() {
        jdbc.execute("""
                CREATE TABLE IF NOT EXISTS app_role (
                  role_id INT PRIMARY KEY AUTO_INCREMENT,
                  role_code VARCHAR(20) NOT NULL UNIQUE,
                  role_name VARCHAR(50) NOT NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """);
        jdbc.execute("""
                CREATE TABLE IF NOT EXISTS app_user (
                  user_id BIGINT PRIMARY KEY AUTO_INCREMENT,
                  username VARCHAR(50) NOT NULL UNIQUE,
                  password_hash VARCHAR(255) NOT NULL,
                  display_name VARCHAR(80) NOT NULL,
                  status TINYINT NOT NULL DEFAULT 1,
                  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  KEY idx_app_user_status (status)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """);
        jdbc.execute("""
                CREATE TABLE IF NOT EXISTS app_user_role (
                  user_id BIGINT NOT NULL,
                  role_id INT NOT NULL,
                  granted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (user_id, role_id),
                  CONSTRAINT fk_aur_user FOREIGN KEY (user_id) REFERENCES app_user (user_id) ON DELETE CASCADE,
                  CONSTRAINT fk_aur_role FOREIGN KEY (role_id) REFERENCES app_role (role_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """);
        jdbc.execute("""
                CREATE TABLE IF NOT EXISTS user_collection (
                  user_id BIGINT NOT NULL,
                  game_id BIGINT UNSIGNED NOT NULL,
                  note VARCHAR(255) NULL,
                  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (user_id, game_id),
                  KEY idx_collection_game (game_id),
                  CONSTRAINT fk_collection_user FOREIGN KEY (user_id) REFERENCES app_user (user_id) ON DELETE CASCADE,
                  CONSTRAINT fk_collection_game FOREIGN KEY (game_id) REFERENCES dim_game (game_id) ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
                """);
    }

    private void seed() {
        seedRole("ADMIN", "管理员");
        seedRole("ANALYST", "数据分析师");
        seedRole("PLAYER", "玩家");
        seedUser("admin", "admin123", "系统管理员", "ADMIN");
        seedUser("analyst", "analyst123", "市场分析师", "ANALYST");
        seedUser("player", "player123", "玩家用户", "PLAYER");
    }

    private void seedRole(String code, String name) {
        Integer count = jdbc.queryForObject("SELECT COUNT(*) FROM app_role WHERE role_code=?", Integer.class, code);
        if (count != null && count == 0) {
            jdbc.update("INSERT INTO app_role(role_code, role_name) VALUES(?,?)", code, name);
        }
    }

    private void seedUser(String username, String rawPassword, String displayName, String roleCode) {
        Integer count = jdbc.queryForObject("SELECT COUNT(*) FROM app_user WHERE username=?", Integer.class, username);
        if (count != null && count == 0) {
            jdbc.update("INSERT INTO app_user(username, password_hash, display_name) VALUES(?,?,?)",
                    username, PasswordUtil.hash(rawPassword), displayName);
            jdbc.update("""
                    INSERT INTO app_user_role(user_id, role_id)
                    SELECT u.user_id, r.role_id FROM app_user u, app_role r
                    WHERE u.username=? AND r.role_code=?
                    """, username, roleCode);
        }
    }

    public Map<String, Object> findByUsername(String username) {
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT user_id, username, password_hash, display_name, status FROM app_user WHERE username=?",
                username);
        return rows.isEmpty() ? null : rows.get(0);
    }

    public String findRole(long userId) {
        List<String> roles = jdbc.queryForList("""
                SELECT r.role_code FROM app_user_role ur
                JOIN app_role r ON r.role_id = ur.role_id
                WHERE ur.user_id=? ORDER BY r.role_id
                """, String.class, userId);
        return roles.isEmpty() ? "PLAYER" : roles.get(0);
    }

    public Map<String, Object> register(String username, String password, String displayName) {
        if (username == null || username.length() < 3 || username.length() > 50) {
            throw new IllegalArgumentException("用户名长度需为 3-50 个字符");
        }
        if (password == null || password.length() < 6) {
            throw new IllegalArgumentException("密码至少 6 位");
        }
        if (findByUsername(username) != null) {
            throw new IllegalArgumentException("用户名已存在");
        }
        String name = displayName == null || displayName.isBlank() ? username : displayName.trim();
        jdbc.update("INSERT INTO app_user(username, password_hash, display_name) VALUES(?,?,?)",
                username, PasswordUtil.hash(password), name);
        jdbc.update("""
                INSERT INTO app_user_role(user_id, role_id)
                SELECT u.user_id, r.role_id FROM app_user u, app_role r
                WHERE u.username=? AND r.role_code='PLAYER'
                """, username);
        Map<String, Object> user = findByUsername(username);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("userId", user.get("user_id"));
        result.put("username", username);
        result.put("displayName", name);
        result.put("role", "PLAYER");
        return result;
    }

    public List<Map<String, Object>> listUsers() {
        return jdbc.queryForList("""
                SELECT u.user_id, u.username, u.display_name, u.status, u.created_at,
                       GROUP_CONCAT(r.role_code ORDER BY r.role_id) AS roles
                FROM app_user u
                LEFT JOIN app_user_role ur ON ur.user_id = u.user_id
                LEFT JOIN app_role r ON r.role_id = ur.role_id
                GROUP BY u.user_id, u.username, u.display_name, u.status, u.created_at
                ORDER BY u.user_id
                """);
    }

    public void changeRole(long userId, String roleCode) {
        Integer exists = jdbc.queryForObject(
                "SELECT COUNT(*) FROM app_role WHERE role_code=?", Integer.class, roleCode);
        if (exists == null || exists == 0) {
            throw new IllegalArgumentException("角色不存在：" + roleCode);
        }
        jdbc.update("DELETE FROM app_user_role WHERE user_id=?", userId);
        jdbc.update("""
                INSERT INTO app_user_role(user_id, role_id)
                SELECT ?, role_id FROM app_role WHERE role_code=?
                """, userId, roleCode);
    }
}
