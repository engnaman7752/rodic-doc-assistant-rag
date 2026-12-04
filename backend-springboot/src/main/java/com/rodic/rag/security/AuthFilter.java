package com.rodic.rag.security;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.model.UserAccount;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

import java.io.IOException;
import java.util.List;
import java.util.Map;

@Component
public class AuthFilter extends OncePerRequestFilter {
    public static final String ATTR_USER = "RODIC_USER";

    private final AuthTokenService tokenService;
    private final JdbcTemplate jdbc;
    private final ObjectMapper mapper = new ObjectMapper();

    public AuthFilter(AuthTokenService tokenService, JdbcTemplate jdbc) {
        this.tokenService = tokenService;
        this.jdbc = jdbc;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String path = req.getRequestURI();
        if ("OPTIONS".equalsIgnoreCase(req.getMethod())
                || !path.startsWith("/api/") || path.equals("/api/health")
                || path.equals("/api/auth/users") || path.equals("/api/auth/login")) {
            chain.doFilter(req, res);
            return;
        }

        String authHeader = req.getHeader("Authorization");
        String rawToken = null;
        if (authHeader != null && authHeader.startsWith("Bearer ")) {
            rawToken = authHeader.substring(7).trim();
        } else if (req.getParameter("token") != null) {
            rawToken = req.getParameter("token").trim();
        }

        if (rawToken != null) {
            Map<String, Object> decoded = tokenService.verifyToken(rawToken);
            if (decoded != null && decoded.get("userId") != null) {
                long userId = ((Number) decoded.get("userId")).longValue();
                List<UserAccount> found = jdbc.query(
                        "SELECT id, username, display_name, role, packages_json FROM users WHERE id = ?",
                        (rs, i) -> parseUser(rs.getLong("id"), rs.getString("username"),
                                rs.getString("display_name"), rs.getString("role"), rs.getString("packages_json")),
                        userId
                );
                if (!found.isEmpty()) {
                    req.setAttribute(ATTR_USER, found.get(0));
                    chain.doFilter(req, res);
                    return;
                }
            }
        }

        res.setStatus(HttpServletResponse.SC_UNAUTHORIZED);
        res.setContentType("application/json");
        res.getWriter().write("{\"error\":\"Authentication required\"}");
    }

    private UserAccount parseUser(long id, String username, String displayName, String role, String pkgsJson) {
        try {
            List<String> pkgs = mapper.readValue(pkgsJson, new TypeReference<>() {});
            return new UserAccount(id, username, displayName, role, pkgs);
        } catch (Exception e) {
            return new UserAccount(id, username, displayName, role, List.of("all"));
        }
    }
}
