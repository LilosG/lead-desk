-- 1. Supporting indexes on scores, score_evidence, and suppression.
--    score_evidence (5.9M+ rows) previously had NO index on score_id, forcing
--    full-table sequential scans on every v_lead_findings / board evaluation.
CREATE INDEX IF NOT EXISTS idx_scores_place_scored
    ON scores (place_id, scored_at DESC, id DESC);

CREATE INDEX IF NOT EXISTS idx_score_evidence_score_id
    ON score_evidence (score_id);

CREATE INDEX IF NOT EXISTS idx_score_evidence_crawl_blocked
    ON score_evidence (score_id)
    WHERE signal = 'crawl_blocked';

CREATE INDEX IF NOT EXISTS idx_suppression_email_lower
    ON suppression (lower(email));

-- 2. Trigger-maintained latest_scores table (1 row per business) so
--    v_latest_score and v_lead_worklist read ~7k indexed rows instead of
--    scanning and external-sorting 550k+ historical score rows.
CREATE TABLE IF NOT EXISTS latest_scores (
    place_id              text PRIMARY KEY REFERENCES businesses(place_id) ON DELETE CASCADE,
    score_id              uuid NOT NULL REFERENCES scores(id) ON DELETE CASCADE,
    run_id                uuid,
    model_version         text NOT NULL,
    scored_at             timestamptz NOT NULL,
    total_score           integer NOT NULL,
    gbp_gap_score         integer,
    website_gap_score     integer,
    reachability_score    integer,
    tier                  text,
    headline_gap          text,
    labels                text[],
    market                text,
    fit_score             integer,
    qualification         text,
    qualification_reasons text[],
    run_finished_at       timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_latest_scores_total
    ON latest_scores (total_score DESC);
CREATE INDEX IF NOT EXISTS idx_latest_scores_qualification
    ON latest_scores (qualification);
CREATE INDEX IF NOT EXISTS idx_latest_scores_tier
    ON latest_scores (tier);
CREATE INDEX IF NOT EXISTS idx_latest_scores_run_id
    ON latest_scores (run_id);

-- Recompute helper for a single business (used on score delete or run rollback).
CREATE OR REPLACE FUNCTION refresh_latest_score_for_place(p_place_id text) RETURNS void AS $$
BEGIN
    DELETE FROM latest_scores WHERE place_id = p_place_id;

    INSERT INTO latest_scores (
        place_id, score_id, run_id, model_version, scored_at,
        total_score, gbp_gap_score, website_gap_score, reachability_score,
        tier, headline_gap, labels, market, fit_score, qualification,
        qualification_reasons, run_finished_at
    )
    SELECT DISTINCT ON (s.place_id)
        s.place_id, s.id, s.run_id, s.model_version, s.scored_at,
        s.total_score, s.gbp_gap_score, s.website_gap_score, s.reachability_score,
        s.tier, s.headline_gap, s.labels, s.market, s.fit_score, s.qualification,
        s.qualification_reasons, r.finished_at
    FROM scores s
    JOIN runs r ON r.id = s.run_id
    WHERE s.place_id = p_place_id
      AND r.finished_at IS NOT NULL
      AND r.dry_run = false
      AND r.status = 'completed'
    ORDER BY s.place_id, s.scored_at DESC, r.finished_at DESC, s.id DESC;
END;
$$ LANGUAGE plpgsql;

-- Initial full backfill.
TRUNCATE TABLE latest_scores;
INSERT INTO latest_scores (
    place_id, score_id, run_id, model_version, scored_at,
    total_score, gbp_gap_score, website_gap_score, reachability_score,
    tier, headline_gap, labels, market, fit_score, qualification,
    qualification_reasons, run_finished_at
)
SELECT DISTINCT ON (s.place_id)
    s.place_id, s.id, s.run_id, s.model_version, s.scored_at,
    s.total_score, s.gbp_gap_score, s.website_gap_score, s.reachability_score,
    s.tier, s.headline_gap, s.labels, s.market, s.fit_score, s.qualification,
    s.qualification_reasons, r.finished_at
FROM scores s
JOIN runs r ON r.id = s.run_id
WHERE r.finished_at IS NOT NULL
  AND r.dry_run = false
  AND r.status = 'completed'
ORDER BY s.place_id, s.scored_at DESC, r.finished_at DESC, s.id DESC;

-- Trigger 1: scores INSERT / UPDATE / DELETE.
CREATE OR REPLACE FUNCTION trg_fn_scores_sync_latest() RETURNS trigger AS $$
DECLARE
    v_finished_at timestamptz;
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF EXISTS (SELECT 1 FROM businesses WHERE place_id = OLD.place_id) THEN
            PERFORM refresh_latest_score_for_place(OLD.place_id);
        END IF;
        RETURN OLD;
    END IF;

    SELECT r.finished_at INTO v_finished_at
    FROM runs r
    WHERE r.id = NEW.run_id
      AND r.finished_at IS NOT NULL
      AND r.dry_run = false
      AND r.status = 'completed';

    IF FOUND THEN
        INSERT INTO latest_scores (
            place_id, score_id, run_id, model_version, scored_at,
            total_score, gbp_gap_score, website_gap_score, reachability_score,
            tier, headline_gap, labels, market, fit_score, qualification,
            qualification_reasons, run_finished_at
        ) VALUES (
            NEW.place_id, NEW.id, NEW.run_id, NEW.model_version, NEW.scored_at,
            NEW.total_score, NEW.gbp_gap_score, NEW.website_gap_score, NEW.reachability_score,
            NEW.tier, NEW.headline_gap, NEW.labels, NEW.market, NEW.fit_score, NEW.qualification,
            NEW.qualification_reasons, v_finished_at
        )
        ON CONFLICT (place_id) DO UPDATE SET
            score_id              = EXCLUDED.score_id,
            run_id                = EXCLUDED.run_id,
            model_version         = EXCLUDED.model_version,
            scored_at             = EXCLUDED.scored_at,
            total_score           = EXCLUDED.total_score,
            gbp_gap_score         = EXCLUDED.gbp_gap_score,
            website_gap_score     = EXCLUDED.website_gap_score,
            reachability_score    = EXCLUDED.reachability_score,
            tier                  = EXCLUDED.tier,
            headline_gap          = EXCLUDED.headline_gap,
            labels                = EXCLUDED.labels,
            market                = EXCLUDED.market,
            fit_score             = EXCLUDED.fit_score,
            qualification         = EXCLUDED.qualification,
            qualification_reasons = EXCLUDED.qualification_reasons,
            run_finished_at       = EXCLUDED.run_finished_at
        WHERE (EXCLUDED.scored_at, EXCLUDED.run_finished_at, EXCLUDED.score_id)
           >= (latest_scores.scored_at, latest_scores.run_finished_at, latest_scores.score_id);
    ELSIF TG_OP = 'UPDATE' THEN
        PERFORM refresh_latest_score_for_place(NEW.place_id);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_scores_sync_latest ON scores;
CREATE TRIGGER trg_scores_sync_latest
AFTER INSERT OR UPDATE OR DELETE ON scores
FOR EACH ROW EXECUTE FUNCTION trg_fn_scores_sync_latest();

-- Trigger 2: runs completion OR invalidation.
CREATE OR REPLACE FUNCTION trg_fn_runs_sync_latest() RETURNS trigger AS $$
DECLARE
    v_was_valid boolean := false;
    v_is_valid  boolean := (NEW.finished_at IS NOT NULL AND NEW.dry_run = false AND NEW.status = 'completed');
    rec         record;
BEGIN
    IF TG_OP = 'UPDATE' THEN
        v_was_valid := (OLD.finished_at IS NOT NULL AND OLD.dry_run = false AND OLD.status = 'completed');
    END IF;

    IF v_is_valid THEN
        INSERT INTO latest_scores (
            place_id, score_id, run_id, model_version, scored_at,
            total_score, gbp_gap_score, website_gap_score, reachability_score,
            tier, headline_gap, labels, market, fit_score, qualification,
            qualification_reasons, run_finished_at
        )
        SELECT DISTINCT ON (s.place_id)
            s.place_id, s.id, s.run_id, s.model_version, s.scored_at,
            s.total_score, s.gbp_gap_score, s.website_gap_score, s.reachability_score,
            s.tier, s.headline_gap, s.labels, s.market, s.fit_score, s.qualification,
            s.qualification_reasons, NEW.finished_at
        FROM scores s
        WHERE s.run_id = NEW.id
        ORDER BY s.place_id, s.scored_at DESC, s.id DESC
        ON CONFLICT (place_id) DO UPDATE SET
            score_id              = EXCLUDED.score_id,
            run_id                = EXCLUDED.run_id,
            model_version         = EXCLUDED.model_version,
            scored_at             = EXCLUDED.scored_at,
            total_score           = EXCLUDED.total_score,
            gbp_gap_score         = EXCLUDED.gbp_gap_score,
            website_gap_score     = EXCLUDED.website_gap_score,
            reachability_score    = EXCLUDED.reachability_score,
            tier                  = EXCLUDED.tier,
            headline_gap          = EXCLUDED.headline_gap,
            labels                = EXCLUDED.labels,
            market                = EXCLUDED.market,
            fit_score             = EXCLUDED.fit_score,
            qualification         = EXCLUDED.qualification,
            qualification_reasons = EXCLUDED.qualification_reasons,
            run_finished_at       = EXCLUDED.run_finished_at
        WHERE (EXCLUDED.scored_at, EXCLUDED.run_finished_at, EXCLUDED.score_id)
           >= (latest_scores.scored_at, latest_scores.run_finished_at, latest_scores.score_id);
    ELSIF v_was_valid AND NOT v_is_valid THEN
        FOR rec IN SELECT DISTINCT place_id FROM latest_scores WHERE run_id = NEW.id LOOP
            PERFORM refresh_latest_score_for_place(rec.place_id);
        END LOOP;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_runs_sync_latest ON runs;
CREATE TRIGGER trg_runs_sync_latest
AFTER INSERT OR UPDATE OF status, finished_at, dry_run ON runs
FOR EACH ROW EXECUTE FUNCTION trg_fn_runs_sync_latest();

-- 3. Point v_latest_score at latest_scores (exact 16 columns in exact order).
CREATE OR REPLACE VIEW v_latest_score AS
SELECT
    ls.score_id,
    ls.place_id,
    ls.run_id,
    ls.model_version,
    ls.scored_at,
    ls.total_score,
    ls.gbp_gap_score,
    ls.website_gap_score,
    ls.reachability_score,
    ls.tier,
    ls.headline_gap,
    ls.labels,
    ls.market,
    ls.fit_score,
    ls.qualification,
    ls.qualification_reasons
FROM latest_scores ls;

-- Append score_id to v_lead_worklist so board queries can check crawl_blocked
-- via idx_score_evidence_crawl_blocked without joining v_lead_findings.
CREATE OR REPLACE VIEW v_lead_worklist AS
SELECT
    b.place_id,
    s.total_score,
    s.tier,
    s.headline_gap,
    b.name,
    b.vertical,
    b.city,
    b.phone,
    b.website_url,
    b.rating,
    b.review_count,
    CASE
        WHEN b.manual_email IS NOT NULL THEN array_prepend(b.manual_email, array_remove(COALESCE(w.emails_found, '{}'::text[]), b.manual_email))
        ELSE w.emails_found
    END AS emails_found,
    w.contact_page_url,
    w.psi_performance,
    w.cms_detected,
    w.has_localbusiness_schema,
    b.formatted_address,
    b.google_maps_uri,
    s.gbp_gap_score,
    s.website_gap_score,
    s.reachability_score,
    s.scored_at,
    s.fit_score,
    s.qualification,
    s.qualification_reasons,
    s.score_id
FROM businesses b
JOIN v_latest_score s ON s.place_id = b.place_id
LEFT JOIN website_enrichment w ON w.place_id = b.place_id
ORDER BY s.total_score DESC;

ANALYZE latest_scores;
ANALYZE score_evidence;
