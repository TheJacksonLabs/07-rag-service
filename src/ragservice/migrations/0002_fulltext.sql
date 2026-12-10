-- Full-text search on chunks (lesson 05).
--
-- A tsvector is a document reduced to normalised words (lexemes) with
-- positions: 'refund':3,9 'card':5. The 'english' configuration drops
-- stopwords and stems with the Snowball stemmer, so "refunds" and
-- "refunded" both become 'refund'.
--
-- A generated column keeps it in sync with the content automatically; the
-- heading is weighted A (most important), the body B, so a match in a
-- section heading counts for more.
ALTER TABLE chunks ADD COLUMN tsv tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', heading), 'A') || setweight(to_tsvector('english', content), 'B')
) STORED;

-- GIN: an inverted index, lexeme -> the rows that contain it. It's what
-- makes "which chunks contain 'chargeback'?" fast without reading them all.
CREATE INDEX chunks_tsv_gin ON chunks USING gin (tsv);
