package com.steamdw.common;

import org.springframework.stereotype.Component;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/**
 * 极简 Redis 客户端（RESP 协议），用于给分析接口做缓存。
 * 不引入额外依赖，Redis 未启动时自动降级为无缓存。
 */
@Component
public class RedisClient {

    private final String host = env("REDIS_HOST", "127.0.0.1");
    private final int port = Integer.parseInt(env("REDIS_PORT", "6379"));
    private Socket socket;
    private InputStream input;
    private OutputStream output;

    private static String env(String key, String defaultValue) {
        String value = System.getenv(key);
        return value == null || value.isBlank() ? defaultValue : value;
    }

    private synchronized boolean connect() {
        if (socket != null && socket.isConnected() && !socket.isClosed()) {
            return true;
        }
        try {
            socket = new Socket(host, port);
            socket.setSoTimeout(2000);
            input = socket.getInputStream();
            output = socket.getOutputStream();
            return true;
        } catch (IOException e) {
            close();
            return false;
        }
    }

    private synchronized void close() {
        try { if (socket != null) socket.close(); } catch (IOException ignored) { }
        socket = null;
        input = null;
        output = null;
    }

    private String readLine() throws IOException {
        StringBuilder sb = new StringBuilder();
        int c;
        while ((c = input.read()) != -1) {
            if (c == '\r') {
                input.read();
                break;
            }
            sb.append((char) c);
        }
        return sb.toString();
    }

    private synchronized String execute(String... args) {
        if (!connect()) {
            return null;
        }
        try {
            StringBuilder sb = new StringBuilder("*" + args.length + "\r\n");
            for (String arg : args) {
                sb.append("$").append(arg.getBytes(StandardCharsets.UTF_8).length).append("\r\n")
                        .append(arg).append("\r\n");
            }
            output.write(sb.toString().getBytes(StandardCharsets.UTF_8));
            output.flush();
            String line = readLine();
            if (line == null || line.isEmpty()) {
                close();
                return null;
            }
            if (line.startsWith("$")) {
                int length = Integer.parseInt(line.substring(1));
                if (length < 0) return null;
                byte[] data = input.readNBytes(length);
                readLine();
                return new String(data, StandardCharsets.UTF_8);
            }
            if (line.startsWith("-")) {
                return null;
            }
            return line.startsWith("+") ? line.substring(1) : line;
        } catch (IOException | RuntimeException e) {
            close();
            return null;
        }
    }

    public String get(String key) {
        return execute("GET", key);
    }

    public void setex(String key, int seconds, String value) {
        execute("SET", key, value, "EX", String.valueOf(seconds));
    }

    public void del(String key) {
        execute("DEL", key);
    }

    public boolean ping() {
        return "PONG".equals(execute("PING"));
    }

    public String info() {
        return host + ":" + port;
    }
}
