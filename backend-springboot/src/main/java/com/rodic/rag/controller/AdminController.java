package com.rodic.rag.controller;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.config.AppProperties;
import com.rodic.rag.model.UserAccount;
import com.rodic.rag.security.AuthFilter;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.*;

@RestController
@RequestMapping("/api/admin")
public class AdminController {
    private final JdbcTemplate jdbc;
    private final AppProperties props;
    private final ObjectMapper mapper = new ObjectMapper();
    private final HttpClient httpClient = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .build();

    public AdminController(JdbcTemplate jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    @GetMapping("/analytics")
    public ResponseEntity<?> analytics(HttpServletRequest req) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        if (!"admin".equals(user.role()) && !"head_office".equals(user.role())) {
            return ResponseEntity.status(403).body(Map.of("error", "Admin or Head Office access required"));
        }

        List<Map<String, Object>> feedbackRows = jdbc.queryForList("""
            SELECT
              f.id, f.message_id, f.rating, f.comment, f.created_at,
              u.username, u.display_name, m.model_used, m.latency_ms,
              (SELECT um.content FROM chat_messages um
               WHERE um.session_id = m.session_id AND um.id < m.id AND um.role = 'user'
               ORDER BY um.id DESC LIMIT 1) AS user_question
            FROM feedback f
            JOIN users u ON u.id = f.user_id
            JOIN chat_messages m ON m.id = f.message_id
            ORDER BY f.id DESC LIMIT 100
        """);

        Map<String, Object> summary = jdbc.queryForMap("""
            SELECT
              COUNT(*) AS total_answers,
              ROUND(AVG(latency_ms), 1) AS avg_latency_ms,
              COALESCE(SUM(tokens_in), 0) AS total_tokens_in,
              COALESCE(SUM(tokens_out), 0) AS total_tokens_out,
              ROUND(COALESCE(SUM(estimated_cost_usd), 0), 6) AS total_cost_usd
            FROM chat_messages WHERE role = 'assistant'
        """);

        Map<String, Object> activeProviders = new LinkedHashMap<>();
        activeProviders.put("llm", "langgraph");
        activeProviders.put("embeddings", "auto");
        try {
            HttpRequest healthReq = HttpRequest.newBuilder()
                    .uri(URI.create(props.getRagServiceUrl() + "/health")).GET().build();
            HttpResponse<String> res = httpClient.send(healthReq, HttpResponse.BodyHandlers.ofString());
            if (res.statusCode() == 200) {
                Map<String, Object> h = mapper.readValue(res.body(), new TypeReference<>() {});
                activeProviders.put("llm", h.getOrDefault("llmProvider", "extractive"));
                activeProviders.put("embeddings", h.getOrDefault("embeddingProvider", "local"));
            }
        } catch (Exception ignored) {}

        List<Map<String, Object>> evalRows = jdbc.queryForList("SELECT * FROM eval_runs ORDER BY id DESC LIMIT 1");
        Map<String, Object> response = new LinkedHashMap<>();
        response.put("activeProviders", activeProviders);
        response.put("summary", summary);
        response.put("feedback", feedbackRows);
        response.put("latestEval", evalRows.isEmpty() ? null : evalRows.get(0));

        return ResponseEntity.ok(response);
    }

    @PostMapping("/eval")
    public ResponseEntity<?> triggerEval(HttpServletRequest req) throws Exception {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        if (!"admin".equals(user.role())) {
            return ResponseEntity.status(403).body(Map.of("error", "Admin role required"));
        }
        HttpRequest evalReq = HttpRequest.newBuilder()
                .uri(URI.create(props.getRagServiceUrl() + "/internal/eval/run"))
                .POST(HttpRequest.BodyPublishers.noBody())
                .build();
        HttpResponse<String> res = httpClient.send(evalReq, HttpResponse.BodyHandlers.ofString());
        Map<String, Object> report = mapper.readValue(res.body(), new TypeReference<>() {});

        jdbc.update("INSERT INTO eval_runs (total_questions, top5_recall, citation_accuracy, details_json) VALUES (?, ?, ?, ?)",
                report.get("totalQuestions"), report.get("top5Recall"), report.get("citationAccuracy"),
                mapper.writeValueAsString(report.get("details")));
        return ResponseEntity.ok(report);
    }
}
