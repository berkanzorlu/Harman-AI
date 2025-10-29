-- Harman AI license and memory schema (SQLite compatible)
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    email           TEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    display_name    TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1,
    is_admin        INTEGER NOT NULL DEFAULT 0,
    allow_self_update INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT
);

CREATE TABLE IF NOT EXISTS licenses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    key             TEXT NOT NULL UNIQUE,
    status          TEXT NOT NULL DEFAULT 'active',
    user_id         INTEGER,
    max_devices     INTEGER NOT NULL DEFAULT 3,
    expires_at      TEXT,
    notes           TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_licenses_key ON licenses(key);

CREATE TABLE IF NOT EXISTS devices (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    license_id      INTEGER NOT NULL,
    hwid            TEXT NOT NULL UNIQUE,
    friendly_name   TEXT,
    last_ip         TEXT,
    last_seen_at    TEXT,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(license_id) REFERENCES licenses(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_devices_hwid ON devices(hwid);

CREATE TABLE IF NOT EXISTS orgs (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS memory_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scope           TEXT NOT NULL,
    key             TEXT NOT NULL,
    value           TEXT NOT NULL,
    tags            TEXT,
    visibility      TEXT NOT NULL DEFAULT 'public',
    user_id         INTEGER,
    org_id          INTEGER,
    ttl_at          TEXT,
    source          TEXT NOT NULL DEFAULT 'agent',
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(org_id) REFERENCES orgs(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_memory_scope_key ON memory_items(scope, key);
CREATE INDEX IF NOT EXISTS idx_memory_tags ON memory_items(tags);

CREATE TABLE IF NOT EXISTS events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    type            TEXT NOT NULL,
    payload         TEXT,
    user_id         INTEGER,
    device_id       INTEGER,
    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL,
    FOREIGN KEY(device_id) REFERENCES devices(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_events_type ON events(type);

CREATE TABLE IF NOT EXISTS developer_settings (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    maintenance_mode  INTEGER NOT NULL DEFAULT 0,
    banned_keywords   TEXT NOT NULL DEFAULT '',
    banned_actions    TEXT NOT NULL DEFAULT '',
    announcement      TEXT,
    planner_provider  TEXT NOT NULL DEFAULT 'maverick',
    openrouter_api_key TEXT,
    gemini_api_key     TEXT,
    created_at        TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at        TEXT
);
