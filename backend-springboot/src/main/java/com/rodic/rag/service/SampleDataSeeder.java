package com.rodic.rag.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.config.AppProperties;
import org.springframework.boot.CommandLineRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.*;

@Component
public class SampleDataSeeder implements CommandLineRunner {
    private final JdbcTemplate jdbc;
    private final DocumentService docService;
    private final AppProperties props;
    private final ObjectMapper mapper = new ObjectMapper();
    private final HttpClient httpClient = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .build();

    public SampleDataSeeder(JdbcTemplate jdbc, DocumentService docService, AppProperties props) {
        this.jdbc = jdbc;
        this.docService = docService;
        this.props = props;
    }

    @Override
    public void run(String... args) {
        if (!props.isAutoSeed()) return;
        Integer readyCount = jdbc.queryForObject("SELECT COUNT(*) FROM documents WHERE status = 'ready'", Integer.class);
        if (readyCount != null && readyCount > 0) return;

        // Clean any failed prior seed attempts before starting fresh
        jdbc.update("DELETE FROM document_versions");
        jdbc.update("DELETE FROM documents");

        // Run sample PDF seeding in background so Spring Boot HTTP port opens immediately
        new Thread(this::seedAllSamples, "sample-seeder").start();
    }

    private void seedAllSamples() {
        Path manifestPath = Path.of(props.getSamplePdfDir(), "manifest.json");
        if (!Files.exists(manifestPath)) return;

        // Wait up to 60s for rag-python FastAPI service to become healthy
        for (int i = 0; i < 60; i++) {
            try {
                HttpRequest req = HttpRequest.newBuilder()
                        .uri(URI.create(props.getRagServiceUrl() + "/health"))
                        .GET().build();
                HttpResponse<String> res = httpClient.send(req, HttpResponse.BodyHandlers.ofString());
                if (res.statusCode() == 200) break;
            } catch (Exception ignored) {}
            try { Thread.sleep(1000); } catch (InterruptedException e) { return; }
        }

        try {
            List<Map<String, Object>> manifest = mapper.readValue(
                    Files.readString(manifestPath), new TypeReference<>() {}
            );
            List<Map<String, Object>> ordered = new ArrayList<>();
            manifest.stream().filter(m -> !"circular".equals(m.get("doc_type"))).forEach(ordered::add);
            manifest.stream().filter(m -> "circular".equals(m.get("doc_type"))).forEach(ordered::add);

            for (Map<String, Object> item : ordered) {
                String filename = (String) item.get("filename");
                Path src = Path.of(props.getSamplePdfDir(), filename);
                if (!Files.exists(src)) continue;

                Path dest = Path.of(props.getUploadDir(), System.currentTimeMillis() + "_" + filename).toAbsolutePath();
                Files.createDirectories(dest.getParent());
                Files.copy(src, dest, StandardCopyOption.REPLACE_EXISTING);

                long[] ids = docService.registerDocumentRecord(
                        (String) item.get("title"),
                        (String) item.get("doc_type"),
                        (String) item.get("issue_date"),
                        (String) item.get("effective_date"),
                        (String) item.get("package_scope"),
                        (String) item.get("amends_doc_title"),
                        (String) item.get("amends_clause"),
                        (String) item.get("amendment_summary"),
                        filename,
                        dest.toString(),
                        "seed"
                );
                docService.ingestSynchronously(ids[0], ids[1]);
            }
        } catch (Exception e) {
            System.err.println("Sample data seeding error: " + e.getMessage());
        }
    }
}
