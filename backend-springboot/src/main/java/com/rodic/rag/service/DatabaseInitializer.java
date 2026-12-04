package com.rodic.rag.service;

import com.rodic.rag.config.AppProperties;
import jakarta.annotation.PostConstruct;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

@Service
public class DatabaseInitializer {
    private final JdbcTemplate jdbc;
    private final AppProperties props;

    public DatabaseInitializer(JdbcTemplate jdbc, AppProperties props) {
        this.jdbc = jdbc;
        this.props = props;
    }

    @PostConstruct
    public void init() throws Exception {
        Files.createDirectories(Path.of(props.getUploadDir()));
        jdbc.execute("PRAGMA busy_timeout = 5000;");
        jdbc.execute("PRAGMA journal_mode = WAL;");
        jdbc.execute("PRAGMA foreign_keys = ON;");

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              username TEXT UNIQUE NOT NULL,
              display_name TEXT NOT NULL,
              role TEXT NOT NULL CHECK(role IN ('admin', 'engineer', 'head_office')),
              packages_json TEXT NOT NULL DEFAULT '["all"]',
              password TEXT NOT NULL DEFAULT 'rodic123',
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS documents (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              title TEXT NOT NULL,
              doc_type TEXT NOT NULL CHECK(doc_type IN ('contract_conditions', 'technical_specification', 'quality_manual', 'circular', 'mom', 'other')),
              rank INTEGER NOT NULL DEFAULT 1,
              issue_date TEXT NOT NULL,
              effective_date TEXT NOT NULL,
              package_scope TEXT NOT NULL DEFAULT 'all',
              packages_json TEXT NOT NULL DEFAULT '["all"]',
              amends_doc_title TEXT,
              amends_clause TEXT,
              amendment_summary TEXT,
              active_version_id INTEGER,
              chunk_count INTEGER NOT NULL DEFAULT 0,
              status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued', 'processing', 'ready', 'failed')),
              error_reason TEXT,
              created_at TEXT NOT NULL DEFAULT (datetime('now')),
              updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS document_versions (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
              version_number INTEGER NOT NULL DEFAULT 1,
              filename TEXT NOT NULL,
              file_path TEXT NOT NULL,
              page_count INTEGER NOT NULL DEFAULT 0,
              ocr_pages_json TEXT NOT NULL DEFAULT '[]',
              is_active INTEGER NOT NULL DEFAULT 1,
              uploaded_by TEXT,
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS chat_sessions (
              id TEXT PRIMARY KEY,
              user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              title TEXT NOT NULL DEFAULT 'New Conversation',
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
              role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
              content TEXT NOT NULL,
              citations_json TEXT NOT NULL DEFAULT '[]',
              as_on_date TEXT,
              latency_ms INTEGER DEFAULT 0,
              tokens_in INTEGER DEFAULT 0,
              tokens_out INTEGER DEFAULT 0,
              estimated_cost_usd REAL DEFAULT 0,
              model_used TEXT,
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              message_id INTEGER NOT NULL REFERENCES chat_messages(id) ON DELETE CASCADE,
              user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              rating TEXT NOT NULL CHECK(rating IN ('up', 'down')),
              comment TEXT DEFAULT '',
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        jdbc.execute("""
            CREATE TABLE IF NOT EXISTS eval_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              total_questions INTEGER NOT NULL,
              top5_recall REAL NOT NULL,
              citation_accuracy REAL NOT NULL,
              details_json TEXT NOT NULL,
              created_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
        """);

        seedUsers();
    }

    public void seedUsers() {
        List<Object[]> users = List.of(
                new Object[]{"admin", "Admin (Document Controller)", "admin", "[\"all\"]"},
                new Object[]{"ho_director", "Head Office (Chief Engineer)", "head_office", "[\"all\"]"},
                new Object[]{"eng_pkg1", "Engineer — PKG-1 Only", "engineer", "[\"PKG-1\"]"},
                new Object[]{"eng_pkg2", "Engineer — PKG-2 Only", "engineer", "[\"PKG-2\"]"},
                new Object[]{"eng_pkg3", "Engineer — PKG-3 Only", "engineer", "[\"PKG-3\"]"},
                new Object[]{"eng_pkg12", "Engineer — PKG-1 & PKG-2", "engineer", "[\"PKG-1\",\"PKG-2\"]"}
        );
        for (Object[] u : users) {
            jdbc.update("""
                INSERT INTO users (username, display_name, role, packages_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    display_name = excluded.display_name,
                    role = excluded.role,
                    packages_json = excluded.packages_json
            """, u[0], u[1], u[2], u[3]);
        }
    }
}
