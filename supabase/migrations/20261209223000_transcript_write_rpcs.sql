-- ============================================================
-- OFFSCRIPT: NARROWLY SCOPED TRANSCRIPT WRITE RPC FUNCTIONS
--
-- Purpose:
-- Provide server-only, ownership-verified, atomic database write
-- operations for `public.session_transcripts` and
-- `public.transcript_improvements`, while keeping direct table
-- INSERT/UPDATE privileges restricted for `authenticated` users.
--
-- Do NOT execute automatically; review before applying.
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. Create canonical original transcript for a speaking session
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_create_session_transcript(
    p_user_id UUID,
    p_speaking_session_id UUID,
    p_original_text TEXT DEFAULT NULL,
    p_transcription_status TEXT DEFAULT 'pending',
    p_transcription_provider TEXT DEFAULT NULL,
    p_error_message TEXT DEFAULT NULL,
    p_attempt_count INTEGER DEFAULT 0,
    p_processed_at TIMESTAMPTZ DEFAULT NULL
)
RETURNS public.session_transcripts
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_row public.session_transcripts;
BEGIN
    PERFORM 1
    FROM public.speaking_sessions
    WHERE id = p_speaking_session_id
      AND user_id = p_user_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Speaking session not found'
            USING ERRCODE = 'P0002';
    END IF;

    INSERT INTO public.session_transcripts (
        speaking_session_id,
        user_id,
        original_text,
        transcription_status,
        transcription_provider,
        error_message,
        attempt_count,
        processed_at
    )
    VALUES (
        p_speaking_session_id,
        p_user_id,
        p_original_text,
        p_transcription_status,
        p_transcription_provider,
        p_error_message,
        COALESCE(p_attempt_count, 0),
        p_processed_at
    )
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_create_session_transcript(
    UUID, UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, TIMESTAMPTZ
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_create_session_transcript(
    UUID, UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, TIMESTAMPTZ
) TO service_role;

-- ------------------------------------------------------------
-- 2. Update transcription metadata / controlled retry text
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_update_session_transcript(
    p_user_id UUID,
    p_speaking_session_id UUID,
    p_original_text TEXT DEFAULT NULL,
    p_transcription_status TEXT DEFAULT NULL,
    p_transcription_provider TEXT DEFAULT NULL,
    p_error_message TEXT DEFAULT NULL,
    p_attempt_count INTEGER DEFAULT NULL,
    p_processed_at TIMESTAMPTZ DEFAULT NULL
)
RETURNS public.session_transcripts
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_existing public.session_transcripts;
    v_updated public.session_transcripts;
    v_next_status TEXT;
    v_next_text TEXT;
BEGIN
    SELECT *
    INTO v_existing
    FROM public.session_transcripts
    WHERE speaking_session_id = p_speaking_session_id
      AND user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Transcript not found'
            USING ERRCODE = 'P0002';
    END IF;

    IF p_original_text IS NOT NULL AND v_existing.original_text IS NOT NULL THEN
        RAISE EXCEPTION 'Existing original_text is immutable'
            USING ERRCODE = '23505';
    END IF;

    IF p_transcription_status IS NOT NULL THEN
        IF v_existing.transcription_status = 'completed'
           AND p_transcription_status <> 'completed' THEN
            RAISE EXCEPTION 'Completed transcript status cannot be changed'
                USING ERRCODE = '23505';
        END IF;

        IF v_existing.transcription_status = 'processing'
           AND p_transcription_status = 'pending' THEN
            RAISE EXCEPTION 'Invalid transcription status transition'
                USING ERRCODE = '22023';
        END IF;
    END IF;

    v_next_status := COALESCE(p_transcription_status, v_existing.transcription_status);
    v_next_text := COALESCE(p_original_text, v_existing.original_text);

    IF v_next_status = 'completed' AND v_next_text IS NULL THEN
        RAISE EXCEPTION 'original_text is required when completed'
            USING ERRCODE = '22023';
    END IF;

    UPDATE public.session_transcripts
    SET
        original_text = COALESCE(p_original_text, original_text),
        transcription_status = COALESCE(p_transcription_status, transcription_status),
        transcription_provider = COALESCE(p_transcription_provider, transcription_provider),
        error_message = COALESCE(p_error_message, error_message),
        attempt_count = COALESCE(p_attempt_count, attempt_count),
        processed_at = COALESCE(p_processed_at, processed_at)
    WHERE id = v_existing.id
      AND user_id = p_user_id
    RETURNING * INTO v_updated;

    RETURN v_updated;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_update_session_transcript(
    UUID, UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, TIMESTAMPTZ
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_update_session_transcript(
    UUID, UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, TIMESTAMPTZ
) TO service_role;

-- ------------------------------------------------------------
-- 3. Create improved transcript version (preserving original_text)
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_create_transcript_improvement(
    p_user_id UUID,
    p_speaking_session_id UUID,
    p_improved_text TEXT DEFAULT NULL,
    p_improvement_preferences JSONB DEFAULT '{}'::jsonb,
    p_status TEXT DEFAULT 'pending',
    p_provider TEXT DEFAULT NULL,
    p_model TEXT DEFAULT NULL,
    p_prompt_version TEXT DEFAULT NULL,
    p_error_message TEXT DEFAULT NULL,
    p_is_selected BOOLEAN DEFAULT FALSE
)
RETURNS public.transcript_improvements
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_transcript_id UUID;
    v_row public.transcript_improvements;
BEGIN
    SELECT id
    INTO v_transcript_id
    FROM public.session_transcripts
    WHERE speaking_session_id = p_speaking_session_id
      AND user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Transcript not found'
            USING ERRCODE = 'P0002';
    END IF;

    IF COALESCE(p_is_selected, FALSE) IS TRUE THEN
        IF p_status <> 'completed' THEN
            RAISE EXCEPTION 'Only completed improvements can be selected'
                USING ERRCODE = '22023';
        END IF;

        UPDATE public.transcript_improvements
        SET is_selected = FALSE
        WHERE transcript_id = v_transcript_id
          AND user_id = p_user_id
          AND is_selected = TRUE;
    END IF;

    INSERT INTO public.transcript_improvements (
        transcript_id,
        user_id,
        improved_text,
        improvement_preferences,
        status,
        provider,
        model,
        prompt_version,
        error_message,
        is_selected
    )
    VALUES (
        v_transcript_id,
        p_user_id,
        p_improved_text,
        COALESCE(p_improvement_preferences, '{}'::jsonb),
        COALESCE(p_status, 'pending'),
        p_provider,
        p_model,
        p_prompt_version,
        p_error_message,
        COALESCE(p_is_selected, FALSE)
    )
    RETURNING * INTO v_row;

    RETURN v_row;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_create_transcript_improvement(
    UUID, UUID, TEXT, JSONB, TEXT, TEXT, TEXT, TEXT, TEXT, BOOLEAN
) FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_create_transcript_improvement(
    UUID, UUID, TEXT, JSONB, TEXT, TEXT, TEXT, TEXT, TEXT, BOOLEAN
) TO service_role;

-- ------------------------------------------------------------
-- 4. Atomically switch the selected improvement version
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_select_transcript_improvement(
    p_user_id UUID,
    p_improvement_id UUID
)
RETURNS public.transcript_improvements
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
DECLARE
    v_target public.transcript_improvements;
    v_updated public.transcript_improvements;
BEGIN
    SELECT *
    INTO v_target
    FROM public.transcript_improvements
    WHERE id = p_improvement_id
      AND user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Transcript improvement not found'
            USING ERRCODE = 'P0002';
    END IF;

    IF v_target.status <> 'completed' THEN
        RAISE EXCEPTION 'Only completed improvements can be selected'
            USING ERRCODE = '22023';
    END IF;

    IF v_target.is_selected THEN
        RETURN v_target;
    END IF;

    UPDATE public.transcript_improvements
    SET is_selected = FALSE
    WHERE transcript_id = v_target.transcript_id
      AND user_id = p_user_id
      AND is_selected = TRUE;

    UPDATE public.transcript_improvements
    SET is_selected = TRUE
    WHERE id = v_target.id
      AND user_id = p_user_id
    RETURNING * INTO v_updated;

    RETURN v_updated;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_select_transcript_improvement(UUID, UUID)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_select_transcript_improvement(UUID, UUID)
    TO service_role;

COMMIT;
