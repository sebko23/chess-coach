"""FU-52: assert the machine-checkable performance budgets.

WHAT THIS TEST IS, AND WHAT IT IS NOT

The budgets in ``tests/perf/budgets.yaml`` are USER-FACING TARGETS. A perf test
in CI measures the RUNNER. So the assertions here are a REGRESSION GATE on the
runner's numbers: they catch a change that made the operation dramatically slower
than it was. They are NOT proof that the user-facing target is met, and the budget
file says so in the same words.

THREE THINGS ARE CHECKED

1. The budget file and the prose table in
   ``docs/09_performance/performance-strategy.md`` MUST agree. This is the
   defect FU-52 exists to close: the doc claimed a ``budgets.yaml`` and CI
   assertions that did not exist. If the two forms drift, this fails.
2. Each CI-assertable budget is measured and must stay under its
   ``ci_ceiling_ms`` (a deliberately looser, runner-shaped ceiling).
3. The file's own bookkeeping is coherent: every budget has an id, an
   operation, three numbers, a reason, and either a measured_by + ci_ceiling_ms
   (CI-assertable) or a local_command (local-only).

The last test in this file is a NEGATIVE CONTROL: it feeds the guard a mutated
table and requires it to fail. A gate that has only ever said OK is not evidence
that it can fail.

Marker: ``@pytest.mark.perf`` (defined in pyproject.toml; --strict-markers).
"""

from __future__ import annotations

import asyncio
import io
import re
import sqlite3
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import chess.pgn
import pytest
import yaml  # type: ignore[import-untyped]

REPO_ROOT = Path(__file__).resolve().parents[2]
BUDGETS_PATH = REPO_ROOT / "tests" / "perf" / "budgets.yaml"
STRATEGY_PATH = REPO_ROOT / "docs" / "09_performance" / "performance-strategy.md"

# The service package lives under services/ in the multi-source layout.
if str(REPO_ROOT / "services") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "services"))


def _load_budgets() -> dict[str, Any]:
    with BUDGETS_PATH.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    assert isinstance(data, dict), "budgets.yaml must contain a mapping"
    return data


def _budgets_by_id(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    entries = data.get("budgets")
    assert isinstance(entries, list), "budgets.yaml must carry a 'budgets' list"
    out: dict[str, dict[str, Any]] = {}
    for entry in entries:
        assert isinstance(entry, dict), "each budget must be a mapping"
        bid = entry.get("id")
        assert isinstance(bid, str), "each budget needs a string id"
        assert bid, "each budget needs a non-empty id"
        assert bid not in out, f"duplicate budget id: {bid}"
        out[bid] = entry
    return out


def _parse_strategy_table() -> dict[str, dict[str, int]]:
    """Parse the prose budget table into {operation: {p50, p95, ceiling}}."""
    text = STRATEGY_PATH.read_text(encoding="utf-8")
    rows: dict[str, dict[str, int]] = {}
    # The table's durations use three units: '50 ms', '1.2 s', '5 min'. The
    # cells are parsed generically and each duration is converted with
    # _parse_duration_ms, so a unit the table starts using cannot silently
    # stop being parsed (a table that parses one row out of ten is not a
    # guard).
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 4:
            continue
        op = cells[0]
        if op in ("Operation", "---") or set(op) <= {"-", ":"}:
            continue
        try:
            p50 = _parse_duration_ms(cells[1])
            p95 = _parse_duration_ms(cells[2])
            ceiling = _parse_duration_ms(cells[3])
        except AssertionError:
            continue
        rows[op] = {"p50": p50, "p95": p95, "ceiling": ceiling}
    return rows


def _parse_duration_ms(value: str) -> int:
    """Parse '50 ms', '1.2 s', '5 min', '20 min' into milliseconds."""
    text = value.strip().lower()
    match = re.match(r"^([\d.]+)\s*(ms|s|min)$", text)
    assert match, f"unparsable budget duration: {value!r}"
    amount = float(match.group(1))
    unit = match.group(2)
    if unit == "ms":
        return int(amount)
    if unit == "s":
        return int(amount * 1000)
    return int(amount * 60_000)


def _assert_budgets_match_table(
    budgets: dict[str, dict[str, Any]],
    table: dict[str, dict[str, int]],
) -> None:
    """The guard: the machine-checkable form and the prose table must agree."""
    assert table, f"no budget rows parsed from {STRATEGY_PATH}"
    assert len(table) == len(budgets), (
        f"the strategy table has {len(table)} budget rows but budgets.yaml has "
        f"{len(budgets)}: the two forms have drifted"
    )
    for bid, entry in budgets.items():
        op = entry["operation"]
        assert op in table, f"{bid}: operation {op!r} is not in the strategy table"
        row = table[op]
        assert entry["p50_ms"] == row["p50"], (
            f"{bid}: p50 {entry['p50_ms']} ms != strategy table {row['p50']} ms"
        )
        assert entry["p95_ms"] == row["p95"], (
            f"{bid}: p95 {entry['p95_ms']} ms != strategy table {row['p95']} ms"
        )
        assert entry["ceiling_ms"] == row["ceiling"], (
            f"{bid}: ceiling {entry['ceiling_ms']} ms != strategy table {row['ceiling']} ms"
        )


@pytest.mark.perf
def test_budget_file_is_coherent() -> None:
    """Every budget has the fields its assertability needs."""
    data = _load_budgets()
    budgets = _budgets_by_id(data)
    assert len(budgets) == 10, f"expected the ten documented budgets, got {len(budgets)}"
    for bid, entry in budgets.items():
        assert entry.get("operation"), f"{bid}: operation missing"
        for key in ("p50_ms", "p95_ms", "ceiling_ms"):
            assert isinstance(entry.get(key), int), f"{bid}: {key} missing"
            assert entry[key] > 0, f"{bid}: {key} must be positive"
        assert entry.get("reason"), f"{bid}: reason missing"
        if entry.get("ci_assertable"):
            assert entry.get("measured_by"), f"{bid}: ci_assertable without measured_by"
            assert isinstance(entry.get("ci_ceiling_ms"), int), f"{bid}: ci_ceiling_ms missing"
        else:
            assert entry.get("local_command"), f"{bid}: local-only budget without local_command"
            assert entry.get("measured_by") is None, (
                f"{bid}: local-only budget must not claim measured_by"
            )


@pytest.mark.perf
def test_budget_file_matches_the_strategy_table() -> None:
    """The machine-checkable form and the prose table MUST agree.

    This is the guard that closes FU-52's defect: the doc claimed a
    budgets.yaml and CI assertions that did not exist, and nothing noticed.
    """
    _assert_budgets_match_table(_budgets_by_id(_load_budgets()), _parse_strategy_table())


PGN_FIXTURE = """[Event "FU-52 fixture"]
[Site "?"]
[Date "2026.01.01"]
[Round "?"]
[White "perf"]
[Black "perf"]
[Result "*"]

1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 *
"""


@pytest.mark.perf
def test_open_pgn_single_game() -> None:
    """Budget: Open a PGN (single game).

    Measured: the pure-Python open path the gateway uses to slice a PGN into
    per-game blocks, read the game with python-chess, and walk its mainline.
    No engine, no service, deterministic input.
    """
    from chess_coach.gateway.routes.pgn_import import _walk_game

    budget = _budgets_by_id(_load_budgets())["open_pgn_single_game"]
    ceiling_ms = int(budget["ci_ceiling_ms"])

    def open_once() -> int:
        # The budget is "open a PGN (single game)": read the game and walk its
        # mainline. It does not measure the multi-game splitter (which slices
        # on blank lines and therefore treats a standard PGN's header block as
        # its own game -- a different operation).
        game = chess.pgn.read_game(io.StringIO(PGN_FIXTURE))
        assert game is not None, "the fixture must parse as a PGN game"
        positions = _walk_game(game)
        return len(positions)

    positions = open_once()
    assert positions > 1, "the fixture must contain a mainline to walk"

    samples = 200
    start = time.perf_counter()
    for _ in range(samples):
        open_once()
    mean_ms = (time.perf_counter() - start) / samples * 1000
    assert mean_ms <= ceiling_ms, (
        f"opening a PGN took {mean_ms:.2f} ms on this runner, over the "
        f"{ceiling_ms} ms regression ceiling (this is a runner number, not the "
        f"user-facing target)"
    )


@pytest.mark.perf
def test_profile_snapshot_generation(tmp_path: Path) -> None:
    """Budget: Profile snapshot generation.

    Measured: the profile endpoint's aggregation path over the PRODUCTION schema
    (created by the app's own migrate()), with a deterministic fixture. No
    engine, no LLM, no service, no Qdrant.

    The budget is named for the user-facing operation; what this measures is the
    endpoint's aggregation cost on this runner, which is the part that regresses
    silently.
    """
    from chess_coach.gateway.routes.profile import get_profile
    from chess_coach.storage import migrate

    budget = _budgets_by_id(_load_budgets())["profile_snapshot_generation"]
    ceiling_ms = int(budget["ci_ceiling_ms"])

    db_path = tmp_path / "fu52-perf-profile.db"
    migrate(db_path)

    conn = sqlite3.connect(db_path)
    try:
        now = "2026-01-01T00:00:00.000Z"
        # The PRODUCTION schema, as created by migrate() above: games has no
        # white_elo/black_elo columns.
        conn.execute(
            "INSERT INTO games(id, pgn_raw, white, black, date, event, site, result, "
            "import_status, job_id, created_at, updated_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "g1",
                "",
                "perf",
                "opponent",
                "2026-01-01",
                "FU-52 fixture",
                "local",
                "1-0",
                "done",
                None,
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO positions(id, game_id, parent_id, fen, move_uci, "
            "move_san, ply, is_mainline) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "p1",
                "g1",
                None,
                "rnbqkbnr/pppppppp/8/8/8/8/PPPP1PPP/RNBQKBNR w KQkq - 0 1",
                None,
                None,
                0,
                1,
            ),
        )
        conn.execute(
            "INSERT INTO analyses(id, position_id, engine_id, depth, score_cp, score_mate, "
            "best_move, pv_moves, result_json, created_at) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "a1",
                "p1",
                "stockfish",
                22,
                30,
                None,
                "e2e4",
                "e2e4",
                "{}",
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                gateway=SimpleNamespace(settings=SimpleNamespace(sqlite_path=db_path))
            )
        )
    )

    async def call() -> Any:
        return await get_profile("perf", request)

    result = asyncio.run(call())
    assert result.total_games == 1, f"fixture profile must see one game, got {result.total_games}"

    samples = 50
    start = time.perf_counter()
    for _ in range(samples):
        asyncio.run(call())
    mean_ms = (time.perf_counter() - start) / samples * 1000
    assert mean_ms <= ceiling_ms, (
        f"the profile aggregation took {mean_ms:.2f} ms on this runner, over the "
        f"{ceiling_ms} ms regression ceiling (this is a runner number, not the "
        f"user-facing target)"
    )


@pytest.mark.perf
def test_the_drift_guard_bites() -> None:
    """NEGATIVE CONTROL: a mutated table must make the guard fail.

    If this test ever passes while the guard is satisfied, the guard is not
    being exercised - the FU-23 defect class.
    """
    budgets = _budgets_by_id(_load_budgets())
    table = _parse_strategy_table()
    entry = budgets["open_pgn_single_game"]
    original = entry["p50_ms"]
    entry["p50_ms"] = original + 1
    try:
        with pytest.raises(AssertionError):
            _assert_budgets_match_table(budgets, table)
    finally:
        entry["p50_ms"] = original
