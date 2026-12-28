"""PR-B4: ``_split_games`` keeps a standard PGN game's movetext with its headers.

A blank line separates headers from movetext *within* one game; the old
splitter broke at every blank line and stored only the headers as
``pgn_raw``, so the game detail page fetched a header-only PGN and derived
no critical moments.
"""
from __future__ import annotations

from chess_coach.gateway.routes.pgn_import import _split_games

SINGLE = '[Event "T"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 1-0\n'

TWO_GAMES = (
    '[Event "One"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n\n'
    '[Event "Two"]\n[White "C"]\n[Black "D"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n'
)

NO_HEADER = "1. e4 e5 2. Nf3 1-0\n"


def test_single_standard_pgn_keeps_headers_and_movetext() -> None:
    blocks = _split_games(SINGLE)
    assert len(blocks) == 1
    assert "[White \"A\"]" in blocks[0]
    assert "1. e4 e5 2. Nf3 1-0" in blocks[0]


def test_two_standard_games_split_at_the_next_header() -> None:
    blocks = _split_games(TWO_GAMES)
    assert len(blocks) == 2
    assert "[Event \"One\"]" in blocks[0]
    assert "1. e4 e5 1-0" in blocks[0]
    assert "[Event \"One\"]" not in blocks[1]
    assert "[Event \"Two\"]" in blocks[1]
    assert "1. d4 d5 0-1" in blocks[1]


def test_headerless_pgn_is_one_block() -> None:
    blocks = _split_games(NO_HEADER)
    assert blocks == ["1. e4 e5 2. Nf3 1-0"]
