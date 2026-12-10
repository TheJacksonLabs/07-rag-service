-- Caching and cost control (lesson 09).

-- Embeddings by content: the same text embedded by the same model always
-- gives the same vector, so a paid embedding call never needs repeating.
CREATE TABLE embedding_cache (
    embedder    text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('document', 'query')),
    text_hash   text NOT NULL,  -- sha256 of the text: fixed size, whatever the text
    embedding   vector(512) NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (embedder, kind, text_hash)
);

-- Whole answers, keyed by everything that determines them.
CREATE TABLE answer_cache (
    key                 text PRIMARY KEY,
    collection          text NOT NULL REFERENCES collections (name) ON DELETE CASCADE,
    collection_version  bigint NOT NULL,
    question            text NOT NULL,
    -- For the semantic cache: similar (not identical) questions.
    question_embedding  vector(512) NOT NULL,
    response            jsonb NOT NULL,
    sources             text[] NOT NULL,  -- documents that were in the prompt
    refused             boolean NOT NULL,
    created_at          timestamptz NOT NULL DEFAULT now(),
    hits                int NOT NULL DEFAULT 0
);
CREATE INDEX answer_cache_lookup ON answer_cache (collection, collection_version);

-- Every LLM call that cost money: the ledger the budget is checked against.
CREATE TABLE llm_calls (
    id                          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at                  timestamptz NOT NULL DEFAULT now(),
    purpose                     text NOT NULL,  -- answer, rerank, ...
    model                       text NOT NULL,
    input_tokens                int NOT NULL,
    output_tokens               int NOT NULL,
    cache_read_input_tokens     int NOT NULL DEFAULT 0,
    cache_creation_input_tokens int NOT NULL DEFAULT 0,
    cost_usd                    numeric(12, 6) NOT NULL
);
CREATE INDEX llm_calls_created_at ON llm_calls (created_at);

-- Every answer served, whether it came from the cache or the LLM.
CREATE TABLE answer_log (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    collection  text NOT NULL,
    question    text NOT NULL,
    cached      text CHECK (cached IN ('exact', 'semantic')),
    refused     boolean NOT NULL,
    cost_usd    numeric(12, 6) NOT NULL
);
CREATE INDEX answer_log_created_at ON answer_log (created_at);
