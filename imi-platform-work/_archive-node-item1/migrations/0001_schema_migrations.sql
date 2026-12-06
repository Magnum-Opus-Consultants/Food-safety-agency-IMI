-- 0001: bookkeeping only. The migration runner records every applied migration here, with a fingerprint
-- (SHA-256) of the file, so that a change to an applied migration is noticed and refused.
CREATE TABLE schema_migrations (
  version    integer     PRIMARY KEY CHECK (version > 0),
  name       text        NOT NULL,
  checksum   text        NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
  applied_at timestamptz NOT NULL DEFAULT now()
);
