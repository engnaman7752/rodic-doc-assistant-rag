package com.rodic.rag;

import com.rodic.rag.config.AppProperties;
import com.rodic.rag.model.UserAccount;
import com.rodic.rag.service.DatabaseInitializer;
import com.rodic.rag.service.DocumentService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

class DocumentReplacementTest {

    @Test
    void registersAndFiltersDocumentsByPackage(@TempDir Path tmpDir) throws Exception {
        DriverManagerDataSource ds = new DriverManagerDataSource();
        ds.setDriverClassName("org.sqlite.JDBC");
        ds.setUrl("jdbc:sqlite:" + tmpDir.resolve("test_app.db"));

        JdbcTemplate jdbc = new JdbcTemplate(ds);
        AppProperties props = new AppProperties();
        props.setUploadDir(tmpDir.resolve("uploads").toString());

        DatabaseInitializer dbInit = new DatabaseInitializer(jdbc, props);
        dbInit.init();

        DocumentService svc = new DocumentService(jdbc, props);
        svc.registerDocumentRecord(
                "MoM-01 PKG-1", "mom", "2025-02-20", "2025-02-20",
                "PKG-1", null, null, null, "m1.pdf", "/tmp/m1.pdf", "admin"
        );
        svc.registerDocumentRecord(
                "MoM-02 PKG-2", "mom", "2025-03-15", "2025-03-15",
                "PKG-2", null, null, null, "m2.pdf", "/tmp/m2.pdf", "admin"
        );

        UserAccount pkg1 = new UserAccount(3L, "eng_pkg1", "PKG-1", "engineer", List.of("PKG-1"));
        List<Map<String, Object>> visibleToPkg1 = svc.listVisibleDocuments(pkg1);
        assertEquals(1, visibleToPkg1.size());
        assertEquals("MoM-01 PKG-1", visibleToPkg1.get(0).get("title"));

        UserAccount admin = new UserAccount(1L, "admin", "Admin", "admin", List.of("all"));
        assertEquals(2, svc.listVisibleDocuments(admin).size());
    }
}
