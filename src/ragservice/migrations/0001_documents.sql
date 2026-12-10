-- Documents, their chunks, and the chunks' embeddings.

-- pgvector adds the `vector` type, distance operators and vector indexes.
-- It ships with the pgvector/pgvector image; CREATE EXTENSION turns it on
-- in this database.
CREATE EXTENSION IF NOT EXISTS vector;

-- A collection is one searchable set of documents, chunked one way and
-- embedded by one model. Vectors from different embedders (or chunks from
-- different chunkers) must never be mixed, so both are fixed per collection.
CREATE TABLE collections (
    name        text PRIMARY KEY CHECK (name ~ '^[a-z0-9][a-z0-9_-]{0,62}$'),
    chunker     text NOT NULL,   -- e.g. markdown(max_tokens=300)
    embedder    text NOT NULL,   -- e.g. hashing-v1-512
    -- Goes up whenever the collection's content changes (lesson 09 uses it).
    version     bigint NOT NULL DEFAULT 0,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection    text NOT NULL REFERENCES collections (name) ON DELETE CASCADE,
    source        text NOT NULL,          -- the document's ID: its path in the corpus
    title         text NOT NULL,
    content       text NOT NULL,
    metadata      jsonb NOT NULL DEFAULT '{}',
    -- A hash of everything that went into the chunks and vectors. Same hash
    -- means re-ingesting would change nothing, so it's skipped.
    content_hash  text NOT NULL,
    ingested_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (collection, source)
);

CREATE TABLE chunks (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id  bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    -- Copied from the document so searches can filter without a join.
    collection   text NOT NULL,
    ordinal      int NOT NULL,
    heading      text NOT NULL DEFAULT '',
    content      text NOT NULL,
    token_count  int NOT NULL,
    -- 512 dimensions: the size our embedders produce. The type enforces it:
    -- inserting a 384-dimensional vector is an error, not silent garbage.
    embedding    vector(512) NOT NULL,
    UNIQUE (document_id, ordinal)
);

-- An approximate nearest-neighbour index (HNSW) for cosine distance (<=>).
-- Without it, every search computes the distance to every chunk.
CREATE INDEX chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);

CREATE INDEX chunks_collection ON chunks (collection);
