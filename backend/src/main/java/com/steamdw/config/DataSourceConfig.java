package com.steamdw.config;

import com.zaxxer.hikari.HikariDataSource;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Primary;
import org.springframework.jdbc.core.JdbcTemplate;

import javax.sql.DataSource;
import java.util.HashMap;
import java.util.Map;

/**
 * 双数据源：master（3307，可写）/ slave（3308，只读副本）。
 * RoutingDataSource 根据 ReadWriteContext 选择当前线程应使用的库。
 */
@Configuration
public class DataSourceConfig {

    private HikariDataSource build(String prefix, String defaultUrl) {
        String url = env(prefix + "_URL", defaultUrl);
        String user = env(prefix + "_USERNAME", "root");
        String password = env(prefix + "_PASSWORD", "000000");
        HikariDataSource ds = new HikariDataSource();
        ds.setJdbcUrl(url);
        ds.setUsername(user);
        ds.setPassword(password);
        ds.setDriverClassName("com.mysql.cj.jdbc.Driver");
        ds.setMaximumPoolSize(10);
        ds.setMinimumIdle(2);
        ds.setConnectionTimeout(5000);
        ds.setPoolName(prefix.toLowerCase() + "-pool");
        return ds;
    }

    private String env(String key, String defaultValue) {
        String value = System.getenv(key);
        return value == null || value.isBlank() ? defaultValue : value;
    }

    @Bean(name = "masterDataSource")
    public DataSource masterDataSource() {
        return build("DB_MASTER",
                "jdbc:mysql://127.0.0.1:3306/steam_dw?useUnicode=true&characterEncoding=utf8"
                        + "&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai");
    }

    @Bean(name = "slaveDataSource")
    public DataSource slaveDataSource() {
        return build("DB_SLAVE",
                "jdbc:mysql://127.0.0.1:3308/steam_dw?useUnicode=true&characterEncoding=utf8"
                        + "&useSSL=false&allowPublicKeyRetrieval=true&serverTimezone=Asia/Shanghai");
    }

    @Bean
    @Primary
    public DataSource routingDataSource(@Qualifier("masterDataSource") DataSource master,
                                        @Qualifier("slaveDataSource") DataSource slave) {
        RoutingDataSource routing = new RoutingDataSource(isAvailable(slave));
        Map<Object, Object> targets = new HashMap<>();
        targets.put("master", master);
        targets.put("slave", slave);
        routing.setTargetDataSources(targets);
        routing.setDefaultTargetDataSource(master);
        routing.afterPropertiesSet();
        return routing;
    }

    /** 从库未启动时不阻断应用，自动退化为单库读写。 */
    private boolean isAvailable(DataSource dataSource) {
        try (java.sql.Connection connection = dataSource.getConnection()) {
            return connection.isValid(2);
        } catch (Exception e) {
            System.out.println("[DataSource] 从库不可用，读写分离退化为单库模式：" + e.getMessage());
            return false;
        }
    }

    @Bean
    public JdbcTemplate jdbcTemplate(@Qualifier("routingDataSource") DataSource dataSource) {
        return new JdbcTemplate(dataSource);
    }
}
