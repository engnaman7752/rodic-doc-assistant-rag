package com.rodic.rag.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.config.AppProperties;
import com.rodic.rag.model.UserAccount;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.*;

@Service
public class ChatProxyService {
    private final JdbcTemplate jdbc;
    private final AppProperties props;
    private final ObjectMapper mapper = new ObjectMapper();

    public ChatProxyService(JdbcTemplate jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    public void streamChat(UserAccount user, String sessionIdInput, String query, String asOnDate, SseEmitter emitter) {
        new Thread(() -> {
            HttpURLConnection conn = null;
            try {
                String sessionId = (sessionIdInput == null || sessionIdInput.isBlank())
                        ? UUID.randomUUID().toString()
                        : sessionIdInput;

                Integer cnt = jdbc.queryForObject("SELECT COUNT(*) FROM chat_sessions WHERE id = ?", Integer.class, sessionId);
                if (cnt == null || cnt == 0) {
                    String title = query.length() > 60 ? query.substring(0, 60) : query;
                    jdbc.update("INSERT INTO chat_sessions (id, user_id, title) VALUES (?, ?, ?)",
                            sessionId, user.id(), title);
                }

                List<Map<String, Object>> history = jdbc.queryForList(
                        "SELECT role, content FROM chat_messages WHERE session_id = ? ORDER BY id ASC LIMIT 20",
                        sessionId
                );

                jdbc.update("INSERT INTO chat_messages (session_id, role, content, as_on_date) VALUES (?, 'user', ?, ?)",
                        sessionId, query, (asOnDate == null || asOnDate.isBlank()) ? null : asOnDate);

                // Security: pass server-verified role & packages from authenticated UserAccount
                Map<String, Object> payload = new LinkedHashMap<>();
                payload.put("query", query);
                payload.put("userRole", user.role());
                payload.put("allowedPackages", user.packages());
                payload.put("asOnDate", (asOnDate == null || asOnDate.isBlank()) ? null : asOnDate);
                payload.put("history", history);

                byte[] bodyBytes = mapper.writeValueAsBytes(payload);
                conn = (HttpURLConnection) URI.create(props.getRagServiceUrl() + "/internal/chat/stream").toURL().openConnection();
                conn.setRequestMethod("POST");
                conn.setDoOutput(true);
                conn.setConnectTimeout(10_000);
                conn.setReadTimeout(120_000);
                conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                conn.setRequestProperty("Accept", "text/event-stream");
                conn.setFixedLengthStreamingMode(bodyBytes.length);

                try (OutputStream os = conn.getOutputStream()) {
                    os.write(bodyBytes);
                    os.flush();
                }

                int status = conn.getResponseCode();
                if (status >= 400) {
                    throw new IllegalStateException("RAG service returned HTTP " + status);
                }

                try (BufferedReader reader = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                    String currentEvent = "message";
                    String line;
                    while ((line = reader.readLine()) != null) {
                        if (line.startsWith("event: ")) {
                            currentEvent = line.substring(7).trim();
                        } else if (line.startsWith("data: ")) {
                            String rawJson = line.substring(6).trim();
                            if ("delta".equals(currentEvent)) {
                                emitter.send(SseEmitter.event().name("delta").data(rawJson));
                            } else if ("done".equals(currentEvent)) {
                                Map<String, Object> doneData = mapper.readValue(rawJson, new TypeReference<>() {});
                                long msgId = persistAssistantMessage(sessionId, asOnDate, doneData);
                                doneData.put("sessionId", sessionId);
                                doneData.put("messageId", msgId);
                                doneData.remove("answer");
                                emitter.send(SseEmitter.event().name("done").data(mapper.writeValueAsString(doneData)));
                            } else if ("error".equals(currentEvent)) {
                                emitter.send(SseEmitter.event().name("error").data(rawJson));
                            }
                        }
                    }
                }
                emitter.complete();
            } catch (Exception e) {
                try {
                    emitter.send(SseEmitter.event().name("error")
                            .data(mapper.writeValueAsString(Map.of("error", e.getMessage()))));
                } catch (Exception ignored) {}
                emitter.complete();
            } finally {
                if (conn != null) conn.disconnect();
            }
        }).start();
    }

    private long persistAssistantMessage(String sessionId, String asOnDate, Map<String, Object> doneData) throws Exception {
        String answer = String.valueOf(doneData.getOrDefault("answer", ""));
        String citationsJson = mapper.writeValueAsString(doneData.getOrDefault("citations", List.of()));
        int latencyMs = ((Number) doneData.getOrDefault("latencyMs", 0)).intValue();
        int tokensIn = ((Number) doneData.getOrDefault("tokensIn", 0)).intValue();
        int tokensOut = ((Number) doneData.getOrDefault("tokensOut", 0)).intValue();
        double costUsd = ((Number) doneData.getOrDefault("estimatedCostUsd", 0.0)).doubleValue();
        String modelUsed = String.valueOf(doneData.getOrDefault("modelUsed", "grounded-extractive"));

        KeyHolder kh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                INSERT INTO chat_messages (
                    session_id, role, content, citations_json, as_on_date,
                    latency_ms, tokens_in, tokens_out, estimated_cost_usd, model_used
                ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?)
            """, Statement.RETURN_GENERATED_KEYS);
            ps.setString(1, sessionId);
            ps.setString(2, answer);
            ps.setString(3, citationsJson);
            ps.setString(4, (asOnDate == null || asOnDate.isBlank()) ? null : asOnDate);
            ps.setInt(5, latencyMs);
            ps.setInt(6, tokensIn);
            ps.setInt(7, tokensOut);
            ps.setDouble(8, costUsd);
            ps.setString(9, modelUsed);
            return ps;
        }, kh);
        return Objects.requireNonNull(kh.getKey()).longValue();
    }
}
