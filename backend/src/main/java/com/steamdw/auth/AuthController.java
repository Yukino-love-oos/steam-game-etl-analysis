package com.steamdw.auth;

import com.steamdw.common.ApiResponse;
import com.steamdw.common.ReadWriteContext;
import jakarta.servlet.http.HttpSession;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.Map;

@RestController
@RequestMapping("/api/auth")
public class AuthController {

    private final AuthService authService;

    public AuthController(AuthService authService) {
        this.authService = authService;
    }

    @PostMapping("/login")
    public ApiResponse<Map<String, Object>> login(@RequestBody Map<String, String> body, HttpSession session) {
        ReadWriteContext.setReadOnly(false);
        String username = body.getOrDefault("username", "").trim();
        String password = body.getOrDefault("password", "");
        Map<String, Object> user = authService.findByUsername(username);
        if (user == null || !PasswordUtil.verify(password, String.valueOf(user.get("password_hash")))) {
            return ApiResponse.error(401, "用户名或密码错误");
        }
        if (((Number) user.get("status")).intValue() != 1) {
            return ApiResponse.error(403, "账号已被禁用");
        }
        String role = authService.findRole(((Number) user.get("user_id")).longValue());
        session.setAttribute("userId", ((Number) user.get("user_id")).longValue());
        session.setAttribute("username", username);
        session.setAttribute("role", role);
        session.setAttribute("displayName", user.get("display_name"));

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("userId", user.get("user_id"));
        result.put("username", username);
        result.put("displayName", user.get("display_name"));
        result.put("role", role);
        return ApiResponse.ok(result);
    }

    @PostMapping("/register")
    public ApiResponse<Map<String, Object>> register(@RequestBody Map<String, String> body) {
        ReadWriteContext.setReadOnly(false);
        try {
            return ApiResponse.ok(authService.register(
                    body.get("username"), body.get("password"), body.get("displayName")));
        } catch (IllegalArgumentException e) {
            return ApiResponse.error(400, e.getMessage());
        }
    }

    @GetMapping("/me")
    public ApiResponse<Map<String, Object>> me(HttpSession session) {
        Object userId = session.getAttribute("userId");
        if (userId == null) {
            return ApiResponse.error(401, "未登录");
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("userId", userId);
        result.put("username", session.getAttribute("username"));
        result.put("displayName", session.getAttribute("displayName"));
        result.put("role", session.getAttribute("role"));
        return ApiResponse.ok(result);
    }

    @PostMapping("/logout")
    public ApiResponse<Void> logout(HttpSession session) {
        session.invalidate();
        return ApiResponse.ok();
    }
}
