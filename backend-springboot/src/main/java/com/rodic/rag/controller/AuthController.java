package com.rodic.rag.controller;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.model.UserAccount;
import com.rodic.rag.security.AuthFilter;
import com.rodic.rag.security.AuthTokenService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.*;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class AuthController {
    private final JdbcTemplate jdbc;
    private final AuthTokenService tokenService;
    private final ObjectMapper mapper = new ObjectMapper();

    public AuthController(JdbcTemplate jdbc, AuthTokenService tokenService) {
        this.jdbc = jdbc;
        this.tokenService = tokenService;
    }

    @GetMapping("/health")
    public Map<String, Object> health() {
        Integer readyDocs = jdbc.queryForObject("SELECT COUNT(*) FROM documents WHERE status = 'ready'", Integer.class);
        Integer totalChunks = jdbc.queryForObject("SELECT COALESCE(SUM(chunk_count), 0) FROM documents WHERE status = 'ready'", Integer.class);
        return Map.of(
                "ok", true,
                "gateway", "spring-boot",
                "readyDocuments", readyDocs != null ? readyDocs : 0,
                "indexedChunks", totalChunks != null ? totalChunks : 0
        );
    }

    @GetMapping("/auth/users")
    public Map<String, Object> listUsers() {
        List<Map<String, Object>> rows = jdbc.queryForList(
                "SELECT id, username, display_name, role, packages_json FROM users ORDER BY id ASC"
        );
        List<UserAccount> users = rows.stream().map(r -> new UserAccount(
                ((Number) r.get("id")).longValue(),
                (String) r.get("username"),
                (String) r.get("display_name"),
                (String) r.get("role"),
                parsePkgs((String) r.get("packages_json"))
        )).toList();
        return Map.of("users", users);
    }

    @PostMapping("/auth/login")
    public ResponseEntity<?> login(@RequestBody Map<String, String> body) {
        String username = body.get("username");
        if (username == null || username.isBlank()) {
            return ResponseEntity.badRequest().body(Map.of("error", "username is required"));
        }
        List<Map<String, Object>> rows = jdbc.queryForList("SELECT * FROM users WHERE username = ?", username);
        if (rows.isEmpty()) {
            return ResponseEntity.status(401).body(Map.of("error", "Invalid credentials"));
        }
        Map<String, Object> row = rows.get(0);
        if (body.containsKey("password") && !body.get("password").equals(row.get("password"))) {
            return ResponseEntity.status(401).body(Map.of("error", "Invalid credentials"));
        }
        UserAccount user = new UserAccount(
                ((Number) row.get("id")).longValue(),
                (String) row.get("username"),
                (String) row.get("display_name"),
                (String) row.get("role"),
                parsePkgs((String) row.get("packages_json"))
        );
        Map<String, Object> claims = new LinkedHashMap<>();
        claims.put("userId", user.id());
        claims.put("username", user.username());
        claims.put("role", user.role());
        String token = tokenService.signToken(claims);
        return ResponseEntity.ok(Map.of("token", token, "user", user));
    }

    @GetMapping("/auth/me")
    public Map<String, Object> me(HttpServletRequest req) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        return Map.of("user", user);
    }

    private List<String> parsePkgs(String json) {
        try {
            return mapper.readValue(json, new TypeReference<>() {});
        } catch (Exception e) {
            return List.of("all");
        }
    }
}
