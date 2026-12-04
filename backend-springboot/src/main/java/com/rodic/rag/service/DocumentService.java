package com.rodic.rag.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.rodic.rag.config.AppProperties;
import com.rodic.rag.model.UserAccount;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.scheduling.annotation.Async;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.*;

@Service
public class DocumentService {
    private static final Map<String, Integer> DOC_RANKS = Map.of(
            "circular", 4,
            "contract_conditions", 3,
            "technical_specification", 3,
            "quality_manual", 2,
            "mom", 1,
            "other", 1
    );

    private final JdbcTemplate jdbc;
    private final AppProperties props;
    private final ObjectMapper mapper = new ObjectMapper();
    private final HttpClient httpClient = HttpClient.newBuilder()
            .version(HttpClient.Version.HTTP_1_1)
            .build();

    public DocumentService(JdbcTemplate jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    public List<String> normalizePackages(String rawScope) {
        if (rawScope == null || rawScope.isBlank() || "all".equalsIgnoreCase(rawScope.trim())) {
            return List.of("all");
        }
        List<String> list = Arrays.stream(rawScope.split(","))
                .map(s -> s.trim().toUpperCase())
                .filter(s -> !s.isEmpty())
                .toList();
        return list.isEmpty() ? List.of("all") : list;
    }

    public List<Map<String, Object>> listVisibleDocuments(UserAccount user) {
        List<Map<String, Object>> rows = jdbc.queryForList("""
            SELECT d.*, v.version_number, v.filename, v.page_count, v.ocr_pages_json
            FROM documents d
            LEFT JOIN document_versions v ON v.id = d.active_version_id
            ORDER BY d.id ASC
        """);

        List<Map<String, Object>> out = new ArrayList<>();
        for (Map<String, Object> r : rows) {
            List<String> docPkgs = parseJsonList((String) r.get("packages_json"));
            if (!user.canAccessPackages(docPkgs)) continue;

            Map<String, Object> dto = new LinkedHashMap<>();
            dto.put("id", r.get("id"));
            dto.put("title", r.get("title"));
            dto.put("docType", r.get("doc_type"));
            dto.put("rank", r.get("rank"));
            dto.put("issueDate", r.get("issue_date"));
            dto.put("effectiveDate", r.get("effective_date"));
            dto.put("packageScope", r.get("package_scope"));
            dto.put("packages", docPkgs);
            dto.put("amendsDocTitle", r.get("amends_doc_title"));
            dto.put("amendsClause", r.get("amends_clause"));
            dto.put("amendmentSummary", r.get("amendment_summary"));
            dto.put("status", r.get("status"));
            dto.put("errorReason", r.get("error_reason"));
            dto.put("versionNumber", r.get("version_number") != null ? r.get("version_number") : 1);
            dto.put("filename", r.get("filename"));
            dto.put("pageCount", r.get("page_count") != null ? r.get("page_count") : 0);
            dto.put("ocrPages", parseJsonIntList((String) r.get("ocr_pages_json")));
            dto.put("chunkCount", r.get("chunk_count") != null ? r.get("chunk_count") : 0);
            dto.put("updatedAt", r.get("updated_at"));
            out.add(dto);
        }
        return out;
    }

    public Map<String, Object> createAndQueue(
            MultipartFile file,
            String title,
            String docType,
            String issueDate,
            String effectiveDate,
            String packageScope,
            String amendsDocTitle,
            String amendsClause,
            String amendmentSummary,
            String uploadedBy
    ) throws Exception {
        String safeName = System.currentTimeMillis() + "_" +
                Objects.requireNonNullElse(file.getOriginalFilename(), "doc.pdf").replaceAll("[^a-zA-Z0-9._-]", "_");
        Path dest = Path.of(props.getUploadDir(), safeName).toAbsolutePath();
        Files.createDirectories(dest.getParent());
        file.transferTo(dest);

        long[] ids = registerDocumentRecord(
                title, docType, issueDate, effectiveDate, packageScope,
                amendsDocTitle, amendsClause, amendmentSummary,
                Objects.requireNonNullElse(file.getOriginalFilename(), safeName),
                dest.toString(), uploadedBy
        );
        triggerAsyncIngest(ids[0], ids[1]);
        return Map.of("documentId", ids[0], "versionId", ids[1], "status", "queued");
    }

    public long[] registerDocumentRecord(
            String title, String docType, String issueDate, String effectiveDate,
            String packageScope, String amendsDocTitle, String amendsClause, String amendmentSummary,
            String originalFilename, String filePath, String uploadedBy
    ) throws Exception {
        List<String> pkgs = normalizePackages(packageScope);
        String pkgDisplay = pkgs.contains("all") ? "all" : String.join(",", pkgs);
        String pkgsJson = mapper.writeValueAsString(pkgs);
        int rank = DOC_RANKS.getOrDefault(docType, 1);
        String eff = (effectiveDate == null || effectiveDate.isBlank()) ? issueDate : effectiveDate;
        String cleanClause = (amendsClause != null && !amendsClause.isBlank()) ? amendsClause.trim().toUpperCase() : null;

        KeyHolder docKh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                INSERT INTO documents (
                    title, doc_type, rank, issue_date, effective_date,
                    package_scope, packages_json, amends_doc_title, amends_clause,
                    amendment_summary, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued')
            """, Statement.RETURN_GENERATED_KEYS);
            ps.setString(1, title.trim());
            ps.setString(2, docType);
            ps.setInt(3, rank);
            ps.setString(4, issueDate);
            ps.setString(5, eff);
            ps.setString(6, pkgDisplay);
            ps.setString(7, pkgsJson);
            ps.setString(8, amendsDocTitle != null && !amendsDocTitle.isBlank() ? amendsDocTitle.trim() : null);
            ps.setString(9, cleanClause);
            ps.setString(10, amendmentSummary != null && !amendmentSummary.isBlank() ? amendmentSummary.trim() : null);
            return ps;
        }, docKh);
        long docId = Objects.requireNonNull(docKh.getKey()).longValue();

        KeyHolder verKh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                INSERT INTO document_versions (document_id, version_number, filename, file_path, is_active, uploaded_by)
                VALUES (?, 1, ?, ?, 1, ?)
            """, Statement.RETURN_GENERATED_KEYS);
            ps.setLong(1, docId);
            ps.setString(2, originalFilename);
            ps.setString(3, filePath);
            ps.setString(4, uploadedBy);
            return ps;
        }, verKh);
        long verId = Objects.requireNonNull(verKh.getKey()).longValue();

        jdbc.update("UPDATE documents SET active_version_id = ? WHERE id = ?", verId, docId);
        return new long[]{docId, verId};
    }

    public Map<String, Object> replaceAndQueue(long docId, MultipartFile file, String uploadedBy) throws Exception {
        Map<String, Object> existing = jdbc.queryForMap("SELECT * FROM documents WHERE id = ?", docId);
        Integer maxVer = jdbc.queryForObject(
                "SELECT COALESCE(MAX(version_number), 0) FROM document_versions WHERE document_id = ?",
                Integer.class, docId
        );
        int nextVer = (maxVer == null ? 0 : maxVer) + 1;

        String safeName = System.currentTimeMillis() + "_" +
                Objects.requireNonNullElse(file.getOriginalFilename(), "replacement.pdf").replaceAll("[^a-zA-Z0-9._-]", "_");
        Path dest = Path.of(props.getUploadDir(), safeName).toAbsolutePath();
        Files.createDirectories(dest.getParent());
        file.transferTo(dest);

        // Immediately purge old vectors/chunks from rag-python BEFORE updating DB so zero stale answers are possible
        callRagPurge(docId);

        jdbc.update("UPDATE document_versions SET is_active = 0 WHERE document_id = ?", docId);
        KeyHolder verKh = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement("""
                INSERT INTO document_versions (document_id, version_number, filename, file_path, is_active, uploaded_by)
                VALUES (?, ?, ?, ?, 1, ?)
            """, Statement.RETURN_GENERATED_KEYS);
            ps.setLong(1, docId);
            ps.setInt(2, nextVer);
            ps.setString(3, Objects.requireNonNullElse(file.getOriginalFilename(), safeName));
            ps.setString(4, dest.toString());
            ps.setString(5, uploadedBy);
            return ps;
        }, verKh);
        long verId = Objects.requireNonNull(verKh.getKey()).longValue();

        jdbc.update("""
            UPDATE documents
            SET active_version_id = ?, status = 'queued', error_reason = NULL, chunk_count = 0, updated_at = datetime('now')
            WHERE id = ?
        """, verId, docId);

        triggerAsyncIngest(docId, verId);
        return Map.of(
                "documentId", docId,
                "versionId", verId,
                "versionNumber", nextVer,
                "title", existing.get("title"),
                "status", "queued"
        );
    }

    @Async
    public void triggerAsyncIngest(long docId, long verId) {
        ingestSynchronously(docId, verId);
    }

    public void ingestSynchronously(long docId, long verId) {
        jdbc.update("UPDATE documents SET status = 'processing', error_reason = NULL, updated_at = datetime('now') WHERE id = ?", docId);
        try {
            Map<String, Object> doc = jdbc.queryForMap("SELECT * FROM documents WHERE id = ?", docId);
            Map<String, Object> ver = jdbc.queryForMap("SELECT * FROM document_versions WHERE id = ?", verId);

            Map<String, Object> payload = new LinkedHashMap<>();
            payload.put("documentId", docId);
            payload.put("title", doc.get("title"));
            payload.put("docType", doc.get("doc_type"));
            payload.put("issueDate", doc.get("issue_date"));
            payload.put("effectiveDate", doc.get("effective_date"));
            payload.put("packageScope", doc.get("package_scope"));
            payload.put("amendsDocTitle", doc.get("amends_doc_title"));
            payload.put("amendsClause", doc.get("amends_clause"));
            payload.put("amendmentSummary", doc.get("amendment_summary"));
            payload.put("versionNumber", ver.get("version_number"));
            payload.put("filePath", ver.get("file_path"));

            HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create(props.getRagServiceUrl() + "/internal/ingest"))
                    .header("Content-Type", "application/json")
                    .POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(payload)))
                    .build();

            HttpResponse<String> res = httpClient.send(req, HttpResponse.BodyHandlers.ofString());
            if (res.statusCode() >= 400) {
                throw new IllegalStateException("RAG ingest HTTP " + res.statusCode() + ": " + res.body());
            }

            Map<String, Object> body = mapper.readValue(res.body(), new TypeReference<>() {});
            int pageCount = ((Number) body.getOrDefault("pageCount", 0)).intValue();
            int chunkCount = ((Number) body.getOrDefault("chunkCount", 0)).intValue();
            String ocrPagesJson = mapper.writeValueAsString(body.getOrDefault("ocrPages", List.of()));

            jdbc.update("UPDATE document_versions SET page_count = ?, ocr_pages_json = ? WHERE id = ?",
                    pageCount, ocrPagesJson, verId);
            jdbc.update("""
                UPDATE documents
                SET status = 'ready', chunk_count = ?, error_reason = NULL, updated_at = datetime('now')
                WHERE id = ?
            """, chunkCount, docId);
        } catch (Exception e) {
            jdbc.update("""
                UPDATE documents
                SET status = 'failed', error_reason = ?, updated_at = datetime('now')
                WHERE id = ?
            """, e.getMessage(), docId);
        }
    }

    public Path resolveAccessiblePdfPath(long docId, UserAccount user) {
        List<Map<String, Object>> docs = jdbc.queryForList("SELECT * FROM documents WHERE id = ?", docId);
        if (docs.isEmpty()) return null;
        Map<String, Object> doc = docs.get(0);
        List<String> docPkgs = parseJsonList((String) doc.get("packages_json"));
        if (!user.canAccessPackages(docPkgs)) {
            throw new SecurityException("Access denied for your assigned package(s)");
        }
        Long activeVerId = ((Number) doc.get("active_version_id")).longValue();
        Map<String, Object> ver = jdbc.queryForMap("SELECT file_path FROM document_versions WHERE id = ?", activeVerId);
        return Path.of((String) ver.get("file_path"));
    }

    public void deleteDocument(long docId) {
        try {
            HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create(props.getRagServiceUrl() + "/internal/documents/" + docId))
                    .DELETE()
                    .build();
            httpClient.send(req, HttpResponse.BodyHandlers.discarding());
        } catch (Exception ignored) {}
        jdbc.update("DELETE FROM documents WHERE id = ?", docId);
    }

    private void callRagPurge(long docId) {
        try {
            HttpRequest req = HttpRequest.newBuilder()
                    .uri(URI.create(props.getRagServiceUrl() + "/internal/purge/" + docId))
                    .POST(HttpRequest.BodyPublishers.noBody())
                    .build();
            httpClient.send(req, HttpResponse.BodyHandlers.discarding());
        } catch (Exception ignored) {}
    }

    private List<String> parseJsonList(String json) {
        try {
            return mapper.readValue(json, new TypeReference<>() {});
        } catch (Exception e) {
            return List.of("all");
        }
    }

    private List<Integer> parseJsonIntList(String json) {
        try {
            return mapper.readValue(json, new TypeReference<>() {});
        } catch (Exception e) {
            return List.of();
        }
    }
}
