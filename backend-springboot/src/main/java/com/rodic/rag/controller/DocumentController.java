package com.rodic.rag.controller;

import com.rodic.rag.model.UserAccount;
import com.rodic.rag.security.AuthFilter;
import com.rodic.rag.service.DocumentService;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Map;

@RestController
@RequestMapping("/api/documents")
public class DocumentController {
    private final DocumentService docService;

    public DocumentController(DocumentService docService) {
        this.docService = docService;
    }

    @GetMapping
    public Map<String, Object> listDocuments(HttpServletRequest req) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        return Map.of("documents", docService.listVisibleDocuments(user));
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<?> uploadDocument(
            HttpServletRequest req,
            @RequestParam("file") MultipartFile file,
            @RequestParam("title") String title,
            @RequestParam(value = "doc_type", defaultValue = "other") String docType,
            @RequestParam("issue_date") String issueDate,
            @RequestParam(value = "effective_date", required = false) String effectiveDate,
            @RequestParam(value = "package_scope", defaultValue = "all") String packageScope,
            @RequestParam(value = "amends_doc_title", required = false) String amendsDocTitle,
            @RequestParam(value = "amends_clause", required = false) String amendsClause,
            @RequestParam(value = "amendment_summary", required = false) String amendmentSummary
    ) throws Exception {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        if (!"admin".equals(user.role())) {
            return ResponseEntity.status(403).body(Map.of("error", "Admin role required"));
        }
        Map<String, Object> res = docService.createAndQueue(
                file, title, docType, issueDate, effectiveDate, packageScope,
                amendsDocTitle, amendsClause, amendmentSummary, user.username()
        );
        return ResponseEntity.accepted().body(res);
    }

    @PostMapping(value = "/{id}/replace", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<?> replaceDocument(
            HttpServletRequest req,
            @PathVariable("id") long docId,
            @RequestParam("file") MultipartFile file
    ) throws Exception {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        if (!"admin".equals(user.role())) {
            return ResponseEntity.status(403).body(Map.of("error", "Admin role required"));
        }
        Map<String, Object> res = docService.replaceAndQueue(docId, file, user.username());
        return ResponseEntity.accepted().body(res);
    }

    @GetMapping("/{id}/pdf")
    public ResponseEntity<?> getPdf(HttpServletRequest req, @PathVariable("id") long docId) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        try {
            Path pdfPath = docService.resolveAccessiblePdfPath(docId, user);
            if (pdfPath == null || !Files.exists(pdfPath)) {
                return ResponseEntity.status(404).body(Map.of("error", "Document PDF not found"));
            }
            Resource resource = new FileSystemResource(pdfPath);
            return ResponseEntity.ok()
                    .contentType(MediaType.APPLICATION_PDF)
                    .header(HttpHeaders.CONTENT_DISPOSITION, "inline; filename=\"" + pdfPath.getFileName() + "\"")
                    .body(resource);
        } catch (SecurityException se) {
            return ResponseEntity.status(403).body(Map.of("error", se.getMessage()));
        }
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<?> deleteDocument(HttpServletRequest req, @PathVariable("id") long docId) {
        UserAccount user = (UserAccount) req.getAttribute(AuthFilter.ATTR_USER);
        if (!"admin".equals(user.role())) {
            return ResponseEntity.status(403).body(Map.of("error", "Admin role required"));
        }
        docService.deleteDocument(docId);
        return ResponseEntity.ok(Map.of("deleted", true, "documentId", docId));
    }
}
