CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.id);
CREATE INDEX IF NOT EXISTS FOR (d:Document) ON (d.title);

CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.id);
CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.title);
CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.page);
CREATE INDEX IF NOT EXISTS FOR (s:Section) ON (s.document_id);

CREATE INDEX IF NOT EXISTS FOR (c:Chunk) ON (c.id);
CREATE INDEX IF NOT EXISTS FOR (c:Chunk) ON (c.document_id);
CREATE INDEX IF NOT EXISTS FOR (c:Chunk) ON (c.start_page);
CREATE INDEX IF NOT EXISTS FOR (c:Chunk) ON (c.end_page);

CREATE INDEX IF NOT EXISTS FOR (r:Reference) ON (r.id);
CREATE INDEX IF NOT EXISTS FOR (r:Reference) ON (r.type);

CREATE INDEX IF NOT EXISTS FOR (c:Citation) ON (c.type);

CREATE INDEX section_document_page IF NOT EXISTS FOR (s:Section) ON (s.document_id, s.page);

CREATE INDEX chunk_document_range IF NOT EXISTS FOR (c:Chunk) ON (c.document_id, c.start_page, c.end_page);
