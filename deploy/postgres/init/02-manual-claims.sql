-- Ai修改+2026-12-30 09:19：增量更新，不重建业务表。已有数据库只执行本文件。
ALTER TABLE claims ADD COLUMN IF NOT EXISTS incident_date DATE,
 ADD COLUMN IF NOT EXISTS review_note TEXT,
 ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ,
 ADD COLUMN IF NOT EXISTS reviewer VARCHAR(80);
CREATE TABLE IF NOT EXISTS claim_materials (
 id UUID PRIMARY KEY,
 claim_id UUID NOT NULL REFERENCES claims(id),
 file_name VARCHAR(150) NOT NULL,
 media_type VARCHAR(50) NOT NULL,
 content BYTEA NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_materials_claim ON claim_materials(claim_id);
