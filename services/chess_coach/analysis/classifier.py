"""Minimal per-move classifier shared by the eval-graph and backfill routes.

Score POV contract (measured on the current tree): ``UCIEngine._parse_info``
builds ``Score(kind, value=int(...))`` straight from the UCI
``info ... score cp|mate N`` token, and the engine pool copies the score
unchanged into ``AnalysisResult``. Neither the pool nor the routes negate it,
so ``analyses.score_cp`` / ``analyses.score_mate`` are **side-to-move POV**
(UCI convention), not White POV.

For the move from ply ``p-1`` (mover to move, score ``s[p-1]``) to ply ``p``
(opponent to move, score ``s[p]``)::

    mover's eval before =  s[p-1]
    mover's eval after  = -s[p]
    cp_loss = max(0, s[p-1] - (-s[p])) = max(0, s[p-1] + s[p])

``cp_delta`` persisted on the analyses row is this ``cp_loss`` (mover POV,
non-negative), and ``classification`` is derived from the cp-loss thresholds
below. A mate score keeps its sign (same side-to-move POV) and is converted
to +/-``MATE_CP`` before the arithmetic, so blundering into a forced mate is
classified instead of skipped.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

# Synthetic centipawn value for a mate score, in the same side-to-move POV.
MATE_CP = 10_000

BLUNDER_THRESHOLD = 300
MISTAKE_THRESHOLD = 100
INACCURACY_THRESHOLD = 50


@dataclass(frozen=True)
class EvalSample:
    """One position's evaluation, side-to-move POV (as stored in analyses)."""

    ply: int
    score_cp: int | None = None
    score_mate: int | None = None


@dataclass(frozen=True)
class MoveClassification:
    """Classification result for one ply (``cp_delta`` is mover POV, >= 0)."""

    ply: int
    classification: str | None
    cp_delta: int | None


def score_to_pov_cp(sample: EvalSample) -> int | None:
    """Return the sample's score in centipawns, side-to-move POV.

    Mate scores map to +/-``MATE_CP`` keeping the sign. Returns ``None`` when
    the sample carries neither a cp nor a mate score.
    """
    if sample.score_mate is not None:
        return MATE_CP if sample.score_mate > 0 else -MATE_CP
    return sample.score_cp


def classify_cp_loss(cp_loss: int) -> str:
    """Map a non-negative cp loss to ``blunder``/``mistake``/``inaccuracy``/``good``."""
    if cp_loss >= BLUNDER_THRESHOLD:
        return "blunder"
    if cp_loss >= MISTAKE_THRESHOLD:
        return "mistake"
    if cp_loss >= INACCURACY_THRESHOLD:
        return "inaccuracy"
    return "good"


def classify_game(evaluations: Sequence[EvalSample]) -> list[MoveClassification]:
    """Classify every move in a game from its ordered position evaluations.

    ``evaluations`` may be in any order; the pass sorts by ply and returns one
    result per sample in ply order. Ply 0 (the starting position) is ``book``
    with ``cp_delta = 0``. A move whose before/after evaluation is missing is
    returned with ``classification=None, cp_delta=None``.
    """
    ordered = sorted(evaluations, key=lambda e: e.ply)
    by_ply = {e.ply: e for e in ordered}
    out: list[MoveClassification] = []
    for sample in ordered:
        if sample.ply == 0:
            out.append(MoveClassification(sample.ply, "book", 0))
            continue
        previous = by_ply.get(sample.ply - 1)
        if previous is None:
            out.append(MoveClassification(sample.ply, None, None))
            continue
        before = score_to_pov_cp(previous)
        after = score_to_pov_cp(sample)
        if before is None or after is None:
            out.append(MoveClassification(sample.ply, None, None))
            continue
        cp_loss = max(0, before + after)
        out.append(MoveClassification(sample.ply, classify_cp_loss(cp_loss), cp_loss))
    return out
