package com.steamdw.common;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.web.servlet.HandlerInterceptor;

/**
 * GET 查询默认路由到从库；写操作、登录、系统信息强制走主库。
 */
public class ReadWriteInterceptor implements HandlerInterceptor {
    @Override
    public boolean preHandle(HttpServletRequest request, HttpServletResponse response, Object handler) {
        String path = request.getRequestURI();
        boolean forceMaster = path.startsWith("/api/auth") || path.startsWith("/api/system")
                || path.startsWith("/api/admin") || path.startsWith("/api/collection");
        boolean readOnly = "GET".equalsIgnoreCase(request.getMethod()) && !forceMaster;
        ReadWriteContext.setReadOnly(readOnly);
        return true;
    }

    @Override
    public void afterCompletion(HttpServletRequest request, HttpServletResponse response, Object handler, Exception ex) {
        ReadWriteContext.clear();
    }
}
