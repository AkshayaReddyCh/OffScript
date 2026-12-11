-- ============================================================
-- OFFSCRIPT DATABASE FOUNDATION
-- PostgreSQL / Supabase
--
-- Review this migration before executing it.
-- Intended for a fresh Offscript schema.
-- Run once in the Supabase SQL Editor or through Supabase CLI.
-- ============================================================

BEGIN;

-- ------------------------------------------------------------
-- 1. PROFILES
-- Supabase Auth owns authentication credentials.
-- The profile ID is exactly the corresponding auth.users ID.
-- ------------------------------------------------------------

CREATE TABLE public.profiles (
    id UUID PRIMARY KEY
        REFERENCES auth.users(id) ON DELETE CASCADE,
    display_name TEXT,
    avatar_url TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ------------------------------------------------------------
-- 2. RESEARCH SESSIONS
-- ------------------------------------------------------------

CREATE TABLE public.research_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL
        REFERENCES public.profiles(id) ON DELETE CASCADE,

    topic TEXT NOT NULL CHECK (LENGTH(TRIM(topic)) > 0),
    category_id TEXT NOT NULL,

    research_duration_minutes INTEGER NOT NULL
        CHECK (research_duration_minutes BETWEEN 1 AND 60),

    actual_research_duration_seconds INTEGER NOT NULL DEFAULT 0
        CHECK (actual_research_duration_seconds >= 0),

    status TEXT NOT NULL DEFAULT 'researching'
        CHECK (status IN (
            'researching',
            'ready_to_speak',
            'speaking',
            'completed',
            'abandoned'
        )),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Required as a target for composite ownership foreign keys.
    CONSTRAINT research_sessions_user_id_id_unique
        UNIQUE (user_id, id)
);

-- ------------------------------------------------------------
-- 3. RESEARCH NOTES
-- One notes record per research session.
-- Composite FK ensures the notes and session have same owner.
-- ------------------------------------------------------------

CREATE TABLE public.research_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    research_session_id UUID NOT NULL,
    user_id UUID NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT research_notes_one_per_session
        UNIQUE (research_session_id),

    CONSTRAINT research_notes_session_owner_fk
        FOREIGN KEY (user_id, research_session_id)
        REFERENCES public.research_sessions(user_id, id)
        ON DELETE CASCADE
);

-- ------------------------------------------------------------
-- 4. SPEAKING SESSIONS
-- Off-the-cuff sessions have no research_session_id.
-- Deep Research speaking attempts must reference a research session.
-- Parent deletion is coordinated by the backend so recordings can
-- be removed from Storage before their database rows are deleted.
-- ------------------------------------------------------------

CREATE TABLE public.speaking_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL
        REFERENCES public.profiles(id) ON DELETE CASCADE,
    research_session_id UUID,

    mode TEXT NOT NULL
        CHECK (mode IN ('off_the_cuff', 'deep_research')),

    topic TEXT NOT NULL CHECK (LENGTH(TRIM(topic)) > 0),

    planned_duration_minutes INTEGER NOT NULL
        CHECK (planned_duration_minutes BETWEEN 1 AND 10),

    actual_duration_seconds INTEGER NOT NULL DEFAULT 0
        CHECK (actual_duration_seconds >= 0),

    status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK (status IN (
            'in_progress',
            'completed',
            'cancelled',
            'failed'
        )),

    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT speaking_sessions_user_id_id_unique
        UNIQUE (user_id, id),

    CONSTRAINT speaking_sessions_research_owner_fk
        FOREIGN KEY (user_id, research_session_id)
        REFERENCES public.research_sessions(user_id, id)
        ON DELETE RESTRICT,

    CONSTRAINT speaking_sessions_mode_research_check
        CHECK (
            (mode = 'off_the_cuff' AND research_session_id IS NULL)
            OR
            (mode = 'deep_research' AND research_session_id IS NOT NULL)
        ),

    CONSTRAINT speaking_sessions_end_after_start_check
        CHECK (ended_at IS NULL OR ended_at >= started_at)
);

-- ------------------------------------------------------------
-- 5. SESSION TRANSCRIPTS
-- One canonical original transcript per speaking session.
-- Retry processing by updating this row, not creating duplicates.
-- ------------------------------------------------------------

CREATE TABLE public.session_transcripts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    speaking_session_id UUID NOT NULL,
    user_id UUID NOT NULL,

    original_text TEXT,

    transcription_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (transcription_status IN (
            'pending',
            'processing',
            'completed',
            'failed'
        )),

    transcription_provider TEXT,
    error_message TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0
        CHECK (attempt_count >= 0),

    processed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT session_transcripts_one_per_speaking_session
        UNIQUE (speaking_session_id),

    CONSTRAINT session_transcripts_user_id_id_unique
        UNIQUE (user_id, id),

    CONSTRAINT session_transcripts_speaking_owner_fk
        FOREIGN KEY (user_id, speaking_session_id)
        REFERENCES public.speaking_sessions(user_id, id)
        ON DELETE CASCADE,

    CONSTRAINT session_transcripts_completed_text_check
        CHECK (
            transcription_status <> 'completed'
            OR original_text IS NOT NULL
        )
);

-- ------------------------------------------------------------
-- 6. TRANSCRIPT IMPROVEMENTS
-- Many improvement versions can belong to one transcript.
-- At most one completed version can be selected.
-- ------------------------------------------------------------

CREATE TABLE public.transcript_improvements (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    transcript_id UUID NOT NULL,
    user_id UUID NOT NULL,

    improved_text TEXT,
    improvement_preferences JSONB NOT NULL DEFAULT '{}'::jsonb,

    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending',
            'processing',
            'completed',
            'failed'
        )),

    provider TEXT,
    model TEXT,
    prompt_version TEXT,
    error_message TEXT,

    is_selected BOOLEAN NOT NULL DEFAULT FALSE,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT transcript_improvements_transcript_owner_fk
        FOREIGN KEY (user_id, transcript_id)
        REFERENCES public.session_transcripts(user_id, id)
        ON DELETE CASCADE,

    CONSTRAINT transcript_improvements_completed_text_check
        CHECK (
            status <> 'completed'
            OR improved_text IS NOT NULL
        ),

    CONSTRAINT transcript_improvements_selection_check
        CHECK (NOT is_selected OR status = 'completed'),

    CONSTRAINT transcript_improvements_preferences_object_check
        CHECK (jsonb_typeof(improvement_preferences) = 'object')
);

CREATE UNIQUE INDEX one_selected_improvement_per_transcript
ON public.transcript_improvements (transcript_id)
WHERE is_selected = TRUE;

-- ------------------------------------------------------------
-- 7. SPEECH FEEDBACK
-- Deterministic metrics only; no AI-generated subjective score.
-- Same session + transcript hash + algorithm version is unique.
-- ------------------------------------------------------------

CREATE TABLE public.speech_feedback (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    speaking_session_id UUID NOT NULL,
    user_id UUID NOT NULL,

    transcript_hash TEXT NOT NULL,

    total_words INTEGER NOT NULL CHECK (total_words >= 0),
    unique_words INTEGER NOT NULL CHECK (unique_words >= 0),
    filler_word_count INTEGER NOT NULL CHECK (filler_word_count >= 0),

    -- Define filler_frequency consistently in application code,
    -- e.g. filler words per 100 spoken words.
    filler_frequency NUMERIC(8, 4)
        CHECK (filler_frequency IS NULL OR filler_frequency >= 0),

    speaking_rate_wpm NUMERIC(8, 2)
        CHECK (speaking_rate_wpm IS NULL OR speaking_rate_wpm >= 0),

    active_speaking_rate_wpm NUMERIC(8, 2)
        CHECK (active_speaking_rate_wpm IS NULL OR active_speaking_rate_wpm >= 0),

    average_sentence_length NUMERIC(8, 2)
        CHECK (average_sentence_length IS NULL OR average_sentence_length >= 0),

    pause_count INTEGER
        CHECK (pause_count IS NULL OR pause_count >= 0),

    total_pause_duration_seconds NUMERIC(10, 2)
        CHECK (
            total_pause_duration_seconds IS NULL
            OR total_pause_duration_seconds >= 0
        ),

    detailed_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    analysis_version TEXT NOT NULL,
    analyzed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT speech_feedback_session_owner_fk
        FOREIGN KEY (user_id, speaking_session_id)
        REFERENCES public.speaking_sessions(user_id, id)
        ON DELETE CASCADE,

    CONSTRAINT speech_feedback_analysis_unique
        UNIQUE (speaking_session_id, transcript_hash, analysis_version),

    CONSTRAINT speech_feedback_word_counts_check
        CHECK (
            unique_words <= total_words
            AND filler_word_count <= total_words
        ),

    CONSTRAINT speech_feedback_metrics_object_check
        CHECK (jsonb_typeof(detailed_metrics) = 'object')
);

-- ------------------------------------------------------------
-- 8. RECORDINGS
-- Metadata only. Audio bytes live in private Supabase Storage.
-- One retained recording per speaking session in this MVP.
-- ------------------------------------------------------------

CREATE TABLE public.recordings (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    speaking_session_id UUID NOT NULL,
    user_id UUID NOT NULL,

    storage_path TEXT NOT NULL UNIQUE,
    mime_type TEXT NOT NULL,
    file_size_bytes BIGINT NOT NULL CHECK (file_size_bytes > 0),
    duration_seconds INTEGER NOT NULL CHECK (duration_seconds >= 0),
    consented_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT recordings_one_per_speaking_session
        UNIQUE (speaking_session_id),

    CONSTRAINT recordings_session_owner_fk
        FOREIGN KEY (user_id, speaking_session_id)
        REFERENCES public.speaking_sessions(user_id, id)
        ON DELETE RESTRICT
);

-- ------------------------------------------------------------
-- 9. INDEXES
-- Unique constraints above already create their own indexes.
-- These indexes support common history and lookup queries.
-- ------------------------------------------------------------

CREATE INDEX idx_research_sessions_user_created
ON public.research_sessions (user_id, created_at DESC);

CREATE INDEX idx_research_sessions_user_status
ON public.research_sessions (user_id, status);

CREATE INDEX idx_research_notes_user
ON public.research_notes (user_id);

CREATE INDEX idx_speaking_sessions_user_started
ON public.speaking_sessions (user_id, started_at DESC);

CREATE INDEX idx_speaking_sessions_research
ON public.speaking_sessions (research_session_id);

CREATE INDEX idx_session_transcripts_user
ON public.session_transcripts (user_id);

CREATE INDEX idx_transcript_improvements_transcript_created
ON public.transcript_improvements (transcript_id, created_at DESC);

CREATE INDEX idx_speech_feedback_session_analyzed
ON public.speech_feedback (speaking_session_id, analyzed_at DESC);

CREATE INDEX idx_recordings_user
ON public.recordings (user_id);

-- ------------------------------------------------------------
-- 10. AUTOMATIC updated_at TRIGGER
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_profiles_updated_at
BEFORE UPDATE ON public.profiles
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_research_sessions_updated_at
BEFORE UPDATE ON public.research_sessions
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_research_notes_updated_at
BEFORE UPDATE ON public.research_notes
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_speaking_sessions_updated_at
BEFORE UPDATE ON public.speaking_sessions
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_session_transcripts_updated_at
BEFORE UPDATE ON public.session_transcripts
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

CREATE TRIGGER trg_transcript_improvements_updated_at
BEFORE UPDATE ON public.transcript_improvements
FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ------------------------------------------------------------
-- 11. CREATE PROFILE AFTER AUTH SIGNUP
-- SECURITY DEFINER is needed because the signup transaction
-- creates a profile on behalf of the newly registered user.
-- ------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
BEGIN
    INSERT INTO public.profiles (id)
    VALUES (NEW.id);

    RETURN NEW;
END;
$$;

CREATE TRIGGER on_auth_user_created
AFTER INSERT ON auth.users
FOR EACH ROW
EXECUTE FUNCTION public.handle_new_user();

-- ------------------------------------------------------------
-- 12. ENABLE ROW LEVEL SECURITY
-- ------------------------------------------------------------

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.research_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.research_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.speaking_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.session_transcripts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.transcript_improvements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.speech_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recordings ENABLE ROW LEVEL SECURITY;

-- ------------------------------------------------------------
-- 13. TABLE PRIVILEGES
-- RLS policies below further restrict access by row.
-- Backend service_role is privileged and must never be exposed
-- in frontend code.
-- ------------------------------------------------------------

GRANT SELECT, UPDATE ON public.profiles TO authenticated;

-- Parent records are deleted through backend workflows so dependent
-- recordings can be removed from private Storage first.
GRANT SELECT, INSERT, UPDATE
ON public.research_sessions TO authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
ON public.research_notes TO authenticated;

GRANT SELECT, INSERT, UPDATE
ON public.speaking_sessions TO authenticated;

GRANT SELECT, DELETE
ON public.session_transcripts TO authenticated;

GRANT SELECT, DELETE
ON public.transcript_improvements TO authenticated;

GRANT SELECT, DELETE
ON public.speech_feedback TO authenticated;

-- Users can read recording metadata. Deletion is performed
-- through a backend workflow that removes Storage object + row.
GRANT SELECT ON public.recordings TO authenticated;

-- ------------------------------------------------------------
-- 14. RLS POLICIES
-- ------------------------------------------------------------

CREATE POLICY profiles_select_own
ON public.profiles
FOR SELECT TO authenticated
USING (id = (SELECT auth.uid()));

CREATE POLICY profiles_update_own
ON public.profiles
FOR UPDATE TO authenticated
USING (id = (SELECT auth.uid()))
WITH CHECK (id = (SELECT auth.uid()));

CREATE POLICY research_sessions_manage_own
ON public.research_sessions
FOR ALL TO authenticated
USING (user_id = (SELECT auth.uid()))
WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY research_notes_manage_own
ON public.research_notes
FOR ALL TO authenticated
USING (user_id = (SELECT auth.uid()))
WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY speaking_sessions_manage_own
ON public.speaking_sessions
FOR ALL TO authenticated
USING (user_id = (SELECT auth.uid()))
WITH CHECK (user_id = (SELECT auth.uid()));

CREATE POLICY session_transcripts_select_own
ON public.session_transcripts
FOR SELECT TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY session_transcripts_delete_own
ON public.session_transcripts
FOR DELETE TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY transcript_improvements_select_own
ON public.transcript_improvements
FOR SELECT TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY transcript_improvements_delete_own
ON public.transcript_improvements
FOR DELETE TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY speech_feedback_select_own
ON public.speech_feedback
FOR SELECT TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY speech_feedback_delete_own
ON public.speech_feedback
FOR DELETE TO authenticated
USING (user_id = (SELECT auth.uid()));

CREATE POLICY recordings_select_own
ON public.recordings
FOR SELECT TO authenticated
USING (user_id = (SELECT auth.uid()));

-- ------------------------------------------------------------
-- 15. PRIVATE AUDIO STORAGE BUCKET
-- ------------------------------------------------------------

INSERT INTO storage.buckets (id, name, public)
VALUES ('offscript-recordings', 'offscript-recordings', FALSE)
ON CONFLICT (id)
DO UPDATE SET public = FALSE;

CREATE POLICY offscript_audio_select_own
ON storage.objects
FOR SELECT TO authenticated
USING (
    bucket_id = 'offscript-recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
);

CREATE POLICY offscript_audio_insert_own
ON storage.objects
FOR INSERT TO authenticated
WITH CHECK (
    bucket_id = 'offscript-recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
);

CREATE POLICY offscript_audio_update_own
ON storage.objects
FOR UPDATE TO authenticated
USING (
    bucket_id = 'offscript-recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
)
WITH CHECK (
    bucket_id = 'offscript-recordings'
    AND (storage.foldername(name))[1] = (SELECT auth.uid())::text
);

-- Audio deletion is coordinated by the backend so it can
-- remove both the Storage object and the recordings row.
-- Do not grant authenticated users direct DELETE on recordings.

COMMIT;

-- ============================================================
-- POST-MIGRATION NOTES
--
-- 1. Keep Supabase service_role credentials server-side only.
-- 2. Backend writes to transcripts, improvements, feedback and
--    recordings use a protected service-role client or a
--    narrowly scoped server-side database role.
-- 3. Storage object deletion and recordings-row deletion must
--    be coordinated by a backend workflow with retry handling.
-- 4. Add tests for RLS using two different authenticated users.
-- 5. This migration assumes these objects do not already exist.
-- ============================================================
