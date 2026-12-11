-- ============================================================
-- OFFSCRIPT: SCOPED SESSION DELETION RPC FUNCTIONS
--
-- Purpose:
-- Provide server-only, ownership-verified atomic deletion for
-- `public.speaking_sessions` and `public.research_sessions`
-- (cascading transcripts, improvements, feedback, and notes, and
-- cleaning up any recordings metadata rows without touching Storage).
--
-- Do NOT execute automatically; review before applying.
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. Delete a speaking session owned by p_user_id
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_delete_speaking_session(
    p_user_id UUID,
    p_speaking_session_id UUID
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    PERFORM 1
    FROM public.speaking_sessions
    WHERE id = p_speaking_session_id
      AND user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Speaking session not found'
            USING ERRCODE = 'P0002';
    END IF;

    -- Remove any recording metadata row first (FK is ON DELETE RESTRICT)
    DELETE FROM public.recordings
    WHERE speaking_session_id = p_speaking_session_id
      AND user_id = p_user_id;

    -- Cascades session_transcripts -> transcript_improvements, and speech_feedback
    DELETE FROM public.speaking_sessions
    WHERE id = p_speaking_session_id
      AND user_id = p_user_id;

    RETURN TRUE;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_delete_speaking_session(UUID, UUID)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_delete_speaking_session(UUID, UUID)
    TO service_role;

-- ------------------------------------------------------------
-- 2. Delete a research session (and linked speaking sessions) owned by p_user_id
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rpc_delete_research_session(
    p_user_id UUID,
    p_research_session_id UUID
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = ''
AS $$
BEGIN
    PERFORM 1
    FROM public.research_sessions
    WHERE id = p_research_session_id
      AND user_id = p_user_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Research session not found'
            USING ERRCODE = 'P0002';
    END IF;

    DELETE FROM public.recordings r
    USING public.speaking_sessions s
    WHERE r.speaking_session_id = s.id
      AND s.research_session_id = p_research_session_id
      AND s.user_id = p_user_id
      AND r.user_id = p_user_id;

    DELETE FROM public.speaking_sessions
    WHERE research_session_id = p_research_session_id
      AND user_id = p_user_id;

    -- Cascades research_notes
    DELETE FROM public.research_sessions
    WHERE id = p_research_session_id
      AND user_id = p_user_id;

    RETURN TRUE;
END;
$$;

REVOKE ALL ON FUNCTION public.rpc_delete_research_session(UUID, UUID)
    FROM PUBLIC, anon, authenticated;

GRANT EXECUTE ON FUNCTION public.rpc_delete_research_session(UUID, UUID)
    TO service_role;

COMMIT;
