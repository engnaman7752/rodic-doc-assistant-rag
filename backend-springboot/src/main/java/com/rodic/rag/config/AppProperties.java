package com.rodic.rag.config;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.stereotype.Component;

@Component
@ConfigurationProperties(prefix = "rodic")
public class AppProperties {
    private String ragServiceUrl = "http://localhost:8000";
    private String uploadDir = "../data/uploads";
    private String samplePdfDir = "../data/sample_pdfs";
    private String authSecret = "rodic-nh44-demo-secret-change-in-prod";
    private boolean autoSeed = true;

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
