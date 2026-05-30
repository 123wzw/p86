CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

CREATE TABLE IF NOT EXISTS documents (
    id VARCHAR PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR NOT NULL,
    file_path VARCHAR NOT NULL,
    pages INTEGER DEFAULT 0,
    status VARCHAR DEFAULT 'uploaded',
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reviews (
    id VARCHAR PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id VARCHAR REFERENCES documents(id) ON DELETE CASCADE,
    author VARCHAR NOT NULL,
    content TEXT NOT NULL,
    page INTEGER,
    position_x FLOAT,
    position_y FLOAT,
    resolved BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS document_versions (
    id VARCHAR PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id VARCHAR REFERENCES documents(id) ON DELETE CASCADE,
    version_number INTEGER DEFAULT 1,
    content_hash VARCHAR,
    description TEXT,
    created_by VARCHAR,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS review_comments (
    id VARCHAR PRIMARY KEY DEFAULT uuid_generate_v4(),
    review_id VARCHAR REFERENCES reviews(id) ON DELETE CASCADE,
    author VARCHAR NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS collaboration_sessions (
    id VARCHAR PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id VARCHAR REFERENCES documents(id) ON DELETE CASCADE,
    user_id VARCHAR NOT NULL,
    user_name VARCHAR,
    connected_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    disconnected_at TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE
);

CREATE INDEX IF NOT EXISTS idx_reviews_document_id ON reviews(document_id);
CREATE INDEX IF NOT EXISTS idx_versions_document_id ON document_versions(document_id);
CREATE INDEX IF NOT EXISTS idx_sessions_document_id ON collaboration_sessions(document_id);
CREATE INDEX IF NOT EXISTS idx_sessions_active ON collaboration_sessions(is_active);
