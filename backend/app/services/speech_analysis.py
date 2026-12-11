from collections import Counter
from dataclasses import dataclass
import hashlib
import logging
import re
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from postgrest.exceptions import APIError

from app.core.config import Settings
from app.core.supabase import (
    AuthenticatedUser,
    create_privileged_supabase_client,
)
from app.schemas.speech_feedback import (
    SpeechAnalysisRequest,
    SpeechFeedbackResponse,
)
from app.services.speaking_sessions import get_speaking_session
from app.services.transcripts import get_transcript

logger = logging.getLogger(__name__)

ANALYSIS_VERSION = "1.0.0"
SPEECH_FEEDBACK_TABLE = "speech_feedback"
RPC_UPSERT_SPEECH_FEEDBACK = "rpc_upsert_speech_feedback"

SINGLE_FILLERS = {
    "um",
    "uh",
    "er",
    "ah",
    "hmm",
    "like",
    "actually",
    "basically",
    "literally",
}
MULTI_FILLERS = ("you know", "i mean", "sort of", "kind of")

WORD_RE = re.compile(r"[A-Za-z0-9']+")
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+")


@dataclass(frozen=True, slots=True)
class DeterministicMetrics:
    transcript_hash: str
    total_words: int
    unique_words: int
    filler_word_count: int
    filler_frequency: float | None
    speaking_rate_wpm: float | None
    active_speaking_rate_wpm: float | None
    average_sentence_length: float | None
    pause_count: int | None
    total_pause_duration_seconds: float | None
    detailed_metrics: dict[str, Any]


def compute_deterministic_metrics(
    original_text: str,
    duration_seconds: int,
    pause_count: int | None = None,
    total_pause_duration_seconds: float | None = None,
) -> DeterministicMetrics:
    """Compute repeatable, deterministic metrics strictly from original_text."""
    transcript_hash = hashlib.sha256(original_text.encode("utf-8")).hexdigest()
    tokens = [t.lower() for t in WORD_RE.findall(original_text)]
    total_words = len(tokens)
    unique_words = len(set(tokens))

    # Count single-word fillers
    filler_breakdown: Counter[str] = Counter()
    for token in tokens:
        if token in SINGLE_FILLERS:
            filler_breakdown[token] += 1

    # Count multi-word fillers
    lowered_text = " ".join(tokens)
    for phrase in MULTI_FILLERS:
        occurrences = len(re.findall(rf"\b{re.escape(phrase)}\b", lowered_text))
        if occurrences > 0:
            filler_breakdown[phrase] += occurrences

    filler_word_count = min(total_words, sum(filler_breakdown.values()))
    filler_frequency = (
        round((filler_word_count / total_words) * 100.0, 4)
        if total_words > 0
        else None
    )

    # Sentence statistics
    raw_sentences = [
        s.strip() for s in SENTENCE_SPLIT_RE.split(original_text) if s.strip()
    ]
    sentence_count = len(raw_sentences) if raw_sentences else (1 if total_words > 0 else 0)
    average_sentence_length = (
        round(total_words / sentence_count, 2) if sentence_count > 0 else None
    )

    # Speaking rate (WPM)
    speaking_rate_wpm: float | None = None
    active_speaking_rate_wpm: float | None = None
    if duration_seconds > 0 and total_words > 0:
        speaking_rate_wpm = round(total_words / (duration_seconds / 60.0), 2)
        if total_pause_duration_seconds is not None:
            active_seconds = max(1.0, duration_seconds - total_pause_duration_seconds)
            active_speaking_rate_wpm = round(
                total_words / (active_seconds / 60.0), 2
            )
        else:
            active_speaking_rate_wpm = speaking_rate_wpm

    # Limited deterministic grammar-pattern checks
    long_sentences = sum(
        1 for s in raw_sentences if len(WORD_RE.findall(s)) > 40
    )
    lowercase_sentence_starts = sum(
        1 for s in raw_sentences if s and s[0].islower()
    )

    vocabulary_diversity = (
        round(unique_words / total_words, 4) if total_words > 0 else 0.0
    )

    detailed_metrics: dict[str, Any] = {
        "sentence_count": sentence_count,
        "vocabulary_diversity": vocabulary_diversity,
        "filler_breakdown": dict(filler_breakdown),
        "grammar_patterns": {
            "long_sentences_over_40_words": long_sentences,
            "lowercase_sentence_starts": lowercase_sentence_starts,
        },
    }

    return DeterministicMetrics(
        transcript_hash=transcript_hash,
        total_words=total_words,
        unique_words=unique_words,
        filler_word_count=filler_word_count,
        filler_frequency=filler_frequency,
        speaking_rate_wpm=speaking_rate_wpm,
        active_speaking_rate_wpm=active_speaking_rate_wpm,
        average_sentence_length=average_sentence_length,
        pause_count=pause_count,
        total_pause_duration_seconds=(
            round(total_pause_duration_seconds, 2)
            if total_pause_duration_seconds is not None
            else None
        ),
        detailed_metrics=detailed_metrics,
    )


def analyze_speaking_session(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
    payload: SpeechAnalysisRequest,
    settings: Settings,
) -> SpeechFeedbackResponse:
    """Compute and persist deterministic speech metrics from the original transcript."""
    session = get_speaking_session(user, speaking_session_id)
    transcript = get_transcript(user, speaking_session_id)

    if (
        transcript.transcription_status != "completed"
        or transcript.original_text is None
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Completed original transcript is required before analysis.",
        )

    duration_seconds = session.actual_duration_seconds or (
        session.planned_duration_minutes * 60
    )
    metrics = compute_deterministic_metrics(
        original_text=transcript.original_text,
        duration_seconds=duration_seconds,
        pause_count=payload.pause_count,
        total_pause_duration_seconds=payload.total_pause_duration_seconds,
    )

    privileged = create_privileged_supabase_client(settings)
    try:
        response = privileged.rpc(
            RPC_UPSERT_SPEECH_FEEDBACK,
            {
                "p_user_id": str(user.id),
                "p_speaking_session_id": str(speaking_session_id),
                "p_transcript_hash": metrics.transcript_hash,
                "p_total_words": metrics.total_words,
                "p_unique_words": metrics.unique_words,
                "p_filler_word_count": metrics.filler_word_count,
                "p_filler_frequency": metrics.filler_frequency,
                "p_speaking_rate_wpm": metrics.speaking_rate_wpm,
                "p_active_speaking_rate_wpm": metrics.active_speaking_rate_wpm,
                "p_average_sentence_length": metrics.average_sentence_length,
                "p_pause_count": metrics.pause_count,
                "p_total_pause_duration_seconds": metrics.total_pause_duration_seconds,
                "p_detailed_metrics": metrics.detailed_metrics,
                "p_analysis_version": ANALYSIS_VERSION,
            },
        ).execute()
    except APIError as exc:
        logger.error(
            "Supabase API error during analyze_speaking_session (code=%s)",
            getattr(exc, "code", None),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to save speech analysis.",
        ) from exc

    data = response.data
    row = data[0] if isinstance(data, list) and data else data
    if not isinstance(row, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to save speech analysis.",
        )
    return SpeechFeedbackResponse.model_validate(row)


def get_speech_analysis(
    user: AuthenticatedUser,
    speaking_session_id: UUID,
) -> SpeechFeedbackResponse:
    """Retrieve the latest deterministic speech analysis for a speaking session."""
    get_speaking_session(user, speaking_session_id)
    try:
        response = (
            user.client.table(SPEECH_FEEDBACK_TABLE)
            .select("*")
            .eq("speaking_session_id", str(speaking_session_id))
            .eq("user_id", str(user.id))
            .order("analyzed_at", desc=True)
            .limit(1)
            .execute()
        )
    except APIError as exc:
        logger.error(
            "Supabase API error during get_speech_analysis (code=%s)",
            getattr(exc, "code", None),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to fetch speech analysis.",
        ) from exc

    rows = response.data or []
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Speech analysis not found.",
        )
    return SpeechFeedbackResponse.model_validate(rows[0])
