-- AI & TECH RADAR — PostgreSQL schema (Phase 2 foundation)
CREATE TABLE roles (id SERIAL PRIMARY KEY, name TEXT UNIQUE NOT NULL);
INSERT INTO roles(name) VALUES ('visitor'),('user'),('editor'),('admin');
CREATE TABLE users (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL, display_name TEXT, role_id INT REFERENCES roles(id) DEFAULT 2,
  created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE categories (id SERIAL PRIMARY KEY, slug TEXT UNIQUE NOT NULL, name_ar TEXT NOT NULL, name_en TEXT);
CREATE TABLE tags (id SERIAL PRIMARY KEY, slug TEXT UNIQUE NOT NULL);
CREATE TABLE news_sources (id SERIAL PRIMARY KEY, name TEXT NOT NULL, homepage TEXT, feed_url TEXT, trusted BOOLEAN DEFAULT false);
CREATE TABLE news (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), title TEXT NOT NULL, summary_ar TEXT,
  original_text TEXT, source_id INT REFERENCES news_sources(id), source_url TEXT UNIQUE NOT NULL,
  company TEXT, category_id INT REFERENCES categories(id), published_at TIMESTAMPTZ,
  fetched_at TIMESTAMPTZ DEFAULT now(), verified BOOLEAN DEFAULT false, is_breaking BOOLEAN DEFAULT false);
CREATE TABLE github_repositories (id BIGINT PRIMARY KEY, full_name TEXT UNIQUE NOT NULL, owner TEXT,
  description TEXT, summary_ar TEXT, html_url TEXT NOT NULL, stars INT DEFAULT 0, forks INT DEFAULT 0,
  open_issues INT DEFAULT 0, language TEXT, license TEXT, created_at TIMESTAMPTZ,
  pushed_at TIMESTAMPTZ, synced_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE repository_releases (id BIGINT PRIMARY KEY, repo_id BIGINT REFERENCES github_repositories(id),
  tag TEXT, name TEXT, published_at TIMESTAMPTZ, html_url TEXT);
CREATE TABLE ai_tools (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), name TEXT NOT NULL, logo_url TEXT,
  description TEXT, uses TEXT, official_url TEXT UNIQUE NOT NULL, pricing TEXT CHECK (pricing IN ('free','paid','freemium','unknown')),
  platforms TEXT[], category_id INT REFERENCES categories(id), added_at TIMESTAMPTZ DEFAULT now(), updated_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE ai_models (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), name TEXT UNIQUE NOT NULL, company TEXT,
  released_at DATE, capabilities TEXT, usage_url TEXT, docs_url TEXT, availability TEXT, license TEXT,
  requirements TEXT, pricing TEXT, context_window TEXT, limitations TEXT, updated_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE articles (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), title TEXT NOT NULL, body TEXT,
  kind TEXT DEFAULT 'lab', author_id UUID REFERENCES users(id), tested_at TIMESTAMPTZ, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE bookmarks (user_id UUID REFERENCES users(id), item_type TEXT, item_id TEXT,
  PRIMARY KEY (user_id, item_type, item_id));
CREATE TABLE follows (user_id UUID REFERENCES users(id), repo_id BIGINT REFERENCES github_repositories(id),
  PRIMARY KEY (user_id, repo_id));
CREATE TABLE notifications (id UUID PRIMARY KEY DEFAULT gen_random_uuid(), user_id UUID REFERENCES users(id),
  kind TEXT, title TEXT, body TEXT, url TEXT, is_read BOOLEAN DEFAULT false, created_at TIMESTAMPTZ DEFAULT now());
CREATE TABLE sync_jobs (id SERIAL PRIMARY KEY, source TEXT NOT NULL, schedule TEXT, enabled BOOLEAN DEFAULT true, last_run TIMESTAMPTZ);
CREATE TABLE sync_logs (id BIGSERIAL PRIMARY KEY, job_id INT REFERENCES sync_jobs(id), status TEXT,
  message TEXT, started_at TIMESTAMPTZ DEFAULT now(), finished_at TIMESTAMPTZ);
CREATE TABLE audit_logs (id BIGSERIAL PRIMARY KEY, user_id UUID REFERENCES users(id), action TEXT,
  details JSONB, created_at TIMESTAMPTZ DEFAULT now());
CREATE INDEX idx_news_published ON news(published_at DESC);
CREATE INDEX idx_repos_stars ON github_repositories(stars DESC);
CREATE INDEX idx_repos_pushed ON github_repositories(pushed_at DESC);
CREATE INDEX idx_tools_category ON ai_tools(category_id);
