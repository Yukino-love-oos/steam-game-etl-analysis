package com.steamdw.common;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import org.springframework.web.servlet.HandlerInterceptor;

import java.nio.charset.StandardCharsets;

/**
 * 基于 Session 的角色鉴权：
 *  - /api/admin/**      仅 ADMIN
 *  - /api/analysis/**   仅 ANALYST / ADMIN
 *  - /api/collection/** 仅 PLAYER / ADMIN
 */
public class AuthInterceptor implements HandlerInterceptor {

    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler)
            throws Exception {
        String path = request.getRequestURI();
        String required = null;
        if (path.startsWith("/api/admin/")) {
            required = "ADMIN";
        } else if (path.startsWith("/api/system/")) {
            required = "ADMIN";
        } else if (path.startsWith("/api/analysis/")) {
            required = "ANALYST";
        } else if (path.startsWith("/api/collection/")) {
            required = "PLAYER";
        }
        if (required == null) {
            return true;
        }

        HttpSession session = request.getSession(false);
        String role = session == null ? null : (String) session.getAttribute("role");
        if (role == null) {
            return reject(response, 401, "未登录或会话已失效");
        }
        if ("ADMIN".equals(role)) {
            return true;
        }
        if (required.equals(role)) {
            return true;
        }
        // ANALYST 也允许查看分析接口之外的公共数据；PLAYER 只允许收藏接口
        return reject(response, 403, "当前角色无权访问：" + path);
    }

    private boolean reject(HttpServletResponse response, int code, String message) throws Exception {
        response.setStatus(code);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.setContentType("application/json;charset=UTF-8");
        response.getWriter().write("{\"code\":" + code + ",\"message\":\"" + message + "\",\"data\":null}");
        return false;
    }
}
