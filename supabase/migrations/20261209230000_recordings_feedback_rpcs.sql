-- ============================================================
-- OFFSCRIPT: RECORDINGS & SPEECH FEEDBACK RPC FUNCTIONS
--
-- Provides server-only, ownership-verified database writes for
-- `public.recordings` and `public.speech_feedback`.
-- Do NOT execute automatically; review before applying.
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. Upsert recording metadata for an opted-in speaking session
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_upsert_recording(
    p_user_id UUID,
    p_speaking_session_id UUID,
    p_storage_path TEXT,
    p_mime_type TEXT,
    p_file_size_bytes BIGINT,
    p_duration_seconds INTEGER,
    p_consented_at TIMESTAMPTZ
)
RETURNS public.recordings
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_row public.recordings;
BEGIN
    PERFORM 1
    FROM public.speaking_sessions
    WHERE id = p_speaking_session_id
      AND user_id = p_user_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Speaking session not found'
            USING ERRCODE = 'P0002';
    END IF;

    INSERT INTO public.recordings (
        speaking_session_id,
        user_id,
        storage_path,
        mime_type,
        file_size_bytes,
        duration_seconds,
        consented_at
    )
    VALUES (
        p_speaking_session_id,
        p_user_id,
        p_storage_path,
        p_mime_type,
        p_file_size_bytes,
        p_duration_seconds,
        p_consented_at
    )
    ON CONFLICT (speaking_session_id)
    DO UPDATE SET
        storage_path = EXCLUDED.storage_path,
        mime_type = EXCLUDED.mime_type,
        file_size_bytes = EXCLUDED.file_size_bytes,
        duration_seconds = EXCLUDED.duration_seconds,
        consented_at = EXCLUDED.consented_at
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_upsert_recording(
    UUID, UUID, TEXT, TEXT, BIGINT, INTEGER, TIMESTAMPTZ
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_upsert_recording(
    UUID, UUID, TEXT, TEXT, BIGINT, INTEGER, TIMESTAMPTZ
) TO service_role;

-- ------------------------------------------------------------
-- 2. Delete recording metadata row (after Storage object cleanup)
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_delete_recording(
    p_user_id UUID,
    p_speaking_session_id UUID
)
RETURNS public.recordings
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_deleted public.recordings;
BEGIN
    DELETE FROM public.recordings
    WHERE speaking_session_id = p_speaking_session_id
      AND user_id = p_user_id
    RETURNING * INTO v_deleted;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Recording not found'
            USING ERRCODE = 'P0002';
    END IF;

    RETURN v_deleted;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_delete_recording(UUID, UUID)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_delete_recording(UUID, UUID)
    TO service_role;

-- ------------------------------------------------------------
-- 3. Upsert deterministic speech feedback (idempotent)
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_upsert_speech_feedback(
    p_user_id UUID,
    p_speaking_session_id UUID,
    p_transcript_hash TEXT,
    p_total_words INTEGER,
    p_unique_words INTEGER,
    p_filler_word_count INTEGER,
    p_filler_frequency NUMERIC,
    p_speaking_rate_wpm NUMERIC,
    p_active_speaking_rate_wpm NUMERIC,
    p_average_sentence_length NUMERIC,
    p_pause_count INTEGER,
    p_total_pause_duration_seconds NUMERIC,
    p_detailed_metrics JSONB,
    p_analysis_version TEXT
)
RETURNS public.speech_feedback
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_row public.speech_feedback;
BEGIN
    PERFORM 1
    FROM public.speaking_sessions
    WHERE id = p_speaking_session_id
      AND user_id = p_user_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Speaking session not found'
            USING ERRCODE = 'P0002';
    END IF;

    INSERT INTO public.speech_feedback (
        speaking_session_id,
        user_id,
        transcript_hash,
        total_words,
        unique_words,
        filler_word_count,
        filler_frequency,
        speaking_rate_wpm,
        active_speaking_rate_wpm,
        average_sentence_length,
        pause_count,
        total_pause_duration_seconds,
        detailed_metrics,
        analysis_version
    )
    VALUES (
        p_speaking_session_id,
        p_user_id,
        p_transcript_hash,
        p_total_words,
        p_unique_words,
        p_filler_word_count,
        p_filler_frequency,
        p_speaking_rate_wpm,
        p_active_speaking_rate_wpm,
        p_average_sentence_length,
        p_pause_count,
        p_total_pause_duration_seconds,
        COALESCE(p_detailed_metrics, '{}'::jsonb),
        p_analysis_version
    )
    ON CONFLICT (speaking_session_id, transcript_hash, analysis_version)
    DO UPDATE SET
        total_words = EXCLUDED.total_words,
        unique_words = EXCLUDED.unique_words,
        filler_word_count = EXCLUDED.filler_word_count,
        filler_frequency = EXCLUDED.filler_frequency,
        speaking_rate_wpm = EXCLUDED.speaking_rate_wpm,
        active_speaking_rate_wpm = EXCLUDED.active_speaking_rate_wpm,
        average_sentence_length = EXCLUDED.average_sentence_length,
        pause_count = EXCLUDED.pause_count,
        total_pause_duration_seconds = EXCLUDED.total_pause_duration_seconds,
        detailed_metrics = EXCLUDED.detailed_metrics,
        analyzed_at = NOW()
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_upsert_speech_feedback(
    UUID, UUID, TEXT, INTEGER, INTEGER, INTEGER, NUMERIC, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, JSONB, TEXT
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_upsert_speech_feedback(
    UUID, UUID, TEXT, INTEGER, INTEGER, INTEGER, NUMERIC, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, JSONB, TEXT
) TO service_role;

COMMIT;
