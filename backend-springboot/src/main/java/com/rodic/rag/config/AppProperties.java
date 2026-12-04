package com.rodic.rag.config;

import jakarta.annotation.PostConstruct;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

import java.nio.file.Files;
import java.nio.file.Path;

@Component
@ConfigurationProperties(prefix = "rodic")
public class AppProperties {
    private String ragServiceUrl = "http://localhost:8000";
    private String uploadDir = "../data/uploads";
    private String samplePdfDir = "../data/sample_pdfs";
    private String authSecret = "rodic-nh44-demo-secret-change-in-prod";
    private boolean autoSeed = true;

    @PostConstruct
    public void normalizeLocalPaths() {
        // Support running from either d:\Rodic or d:\Rodic\backend-springboot in IntelliJ IDEA
        if (!Files.exists(Path.of(samplePdfDir)) && Files.exists(Path.of("data/sample_pdfs"))) {
            samplePdfDir = "data/sample_pdfs";
            if ("../data/uploads".equals(uploadDir)) {
                uploadDir = "data/uploads";
            }
        }
    }

    public String getRagServiceUrl() { return ragServiceUrl; }
    public void setRagServiceUrl(String ragServiceUrl) { this.ragServiceUrl = ragServiceUrl; }

    public String getUploadDir() { return uploadDir; }
    public void setUploadDir(String uploadDir) { this.uploadDir = uploadDir; }

    public String getSamplePdfDir() { return samplePdfDir; }
    public void setSamplePdfDir(String samplePdfDir) { this.samplePdfDir = samplePdfDir; }

    public String getAuthSecret() { return authSecret; }
    public void setAuthSecret(String authSecret) { this.authSecret = authSecret; }

    public boolean isAutoSeed() { return autoSeed; }
    public void setAutoSeed(boolean autoSeed) { this.autoSeed = autoSeed; }
}
