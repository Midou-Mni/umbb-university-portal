-- Université M'hamed Bougara Boumerdes (UMBB) — Information & Announcement Portal
-- Relational PostgreSQL Schema (Idempotent)

CREATE TABLE IF NOT EXISTS departments (
    id SERIAL PRIMARY KEY,
    code VARCHAR(16) NOT NULL UNIQUE,
    name VARCHAR(160) NOT NULL,
    slug VARCHAR(120) NOT NULL UNIQUE,
    head_name VARCHAR(120) NOT NULL,
    building VARCHAR(120) NOT NULL,
    email VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS announcements (
    id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    summary VARCHAR(400) NOT NULL,
    body TEXT NOT NULL,
    category VARCHAR(32) NOT NULL CHECK (
        category IN ('Academic', 'Event', 'Research', 'Administrative')
    ),
    department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    author VARCHAR(120) NOT NULL,
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_announcements_pinned_created
    ON announcements (is_pinned DESC, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_announcements_department_id
    ON announcements (department_id);

CREATE INDEX IF NOT EXISTS idx_announcements_category
    ON announcements (category);
