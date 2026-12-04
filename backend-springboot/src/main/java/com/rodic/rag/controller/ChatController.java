package com.rodic.rag.controller;

import com.rodic.rag.model.UserAccount;
import com.rodic.rag.security.AuthFilter;
import com.rodic.rag.service.ChatProxyService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.List;
import java.util.Map;
import java.util.Objects;

@RestController
@RequestMapping("/api/chat")
public class ChatController {
    private final ChatProxyService chatProxy;
    private final JdbcTemplate jdbc;

    public ChatController(ChatProxyService chatProxy, JdbcTemplate jdbc) {
        this.chatProxy = chatProxy;
        this.jdbc = jdbc;
    }

    @PostMapping(value = "/stream", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter streamChat(HttpServletRequest req, @RequestBody Map<String, Object> body) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        String sessionId = body.get("sessionId") != null ? String.valueOf(body.get("sessionId")) : null;
        String query = body.get("query") != null ? String.valueOf(body.get("query")).trim() : "";
        String asOnDate = body.get("asOnDate") != null ? String.valueOf(body.get("asOnDate")).trim() : null;

        SseEmitter emitter = new SseEmitter(120_000L);
        chatProxy.streamChat(user, sessionId, query, asOnDate, emitter);
        return emitter;
    }

    @GetMapping("/sessions")
    public Map<String, Object> listSessions(HttpServletRequest req) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        List<Map<String, Object>> sessions = jdbc.queryForList(
                "SELECT id, title, created_at FROM chat_sessions WHERE user_id = ? ORDER BY created_at DESC LIMIT 30",
                user.id()
        );
        return Map.of("sessions", sessions);
    }

    @PostMapping("/feedback")
    public ResponseEntity<?> submitFeedback(HttpServletRequest req, @RequestBody Map<String, Object> body) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        Object msgObj = body.get("messageId");
        String rating = body.get("rating") != null ? String.valueOf(body.get("rating")) : "";
        String comment = body.get("comment") != null ? String.valueOf(body.get("comment")).trim() : "";

        if (msgObj == null || (!"up".equals(rating) && !"down".equals(rating))) {
            return ResponseEntity.badRequest().body(Map.of("error", "messageId and rating (up|down) required"));
        }
        long messageId = ((Number) msgObj).longValue();
        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement(
                    "INSERT INTO feedback (message_id, user_id, rating, comment) VALUES (?, ?, ?, ?)",
                    Statement.RETURN_GENERATED_KEYS
            );
            ps.setLong(1, messageId);
            ps.setLong(2, user.id());
            ps.setString(3, rating);
            ps.setString(4, comment);
            return ps;
        }, kh);

        return ResponseEntity.status(201).body(Map.of(
                "id", Objects.requireNonNull(kh.getKey()).longValue(),
                "messageId", messageId,
                "rating", rating,
                "comment", comment
        ));
    }
}
