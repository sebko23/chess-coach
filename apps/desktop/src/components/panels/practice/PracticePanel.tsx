/**
 * PracticePanel — card review UI for training
 *
 * IMPORTANT: The card deck is built from the CURRENTLY LOADED PGN TREE in the
 * active tab, NOT from the SQLite `training_cards` table. If no PGN is loaded
 * in the Practice tab, the deck is empty and the panel will show "UNSEEN: 1"
 * with no progress — this is correct behavior, not a bug.
 *
 * Data flow: currentTab → getTabFile → deckAtomFamily → buildFromTree → positions
 * See SESSION-HANDOVER-PRACTICE-DECK-SOURCE.md for full architecture details.
 */

import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Divider,
  Group,
  Loader,
  Modal,
  Paper,
  Progress,
  SimpleGrid,
  Stack,
  Tabs,
  Text,
  ThemeIcon,
  Tooltip,
} from "@mantine/core";
import { useToggle } from "@mantine/hooks";
import {
  IconArrowBack,
  IconArrowRight,
  IconBook,
  IconCheck,
  IconFlame,
  IconInfoCircle,
  IconTarget,
  IconX,
} from "@tabler/icons-react";
import dayjs from "dayjs";
import { useAtom, useAtomValue, useSetAtom } from "jotai";
import { useCallback, useContext, useEffect, useRef, useState } from "react";
import { useHotkeys } from "react-hotkeys-hook";
import { useTranslation } from "react-i18next";
import { formatDate } from "ts-fsrs";
import { formatNumber } from "@/utils/format";
import { useStore } from "zustand";
import ConfirmModal from "@/components/common/ConfirmModal";
import { TreeStateContext } from "@/components/common/TreeStateContext";
import {
  buildFromTree,
  formatReviewInterval,
  getCardForReview,
  getNextReviewTimes,
  getStats,
  syncDeck,
  updateCardPerformance,
} from "@/components/files/opening";
import {
  currentEvalOpenAtom,
  currentInvisibleAtom,
  currentPracticeTabAtom,
  currentShowCommentsAtom,
  currentTabAtom,
  deckAtomFamily,
  type PracticeData,
  type PracticeSessionStats,
  practiceCardStartTimeAtom,
  practiceSessionStatsAtom,
  practiceStateAtom,
  practiceAutoDifficultyAtom,
} from "@/state/atoms";
import { backendBaseUrlAtom, backendTokenAtom } from "@/state/atoms/coach";
import { getTabFile, getTabGameNumber } from "@/utils/tabs";
import { parsePGN } from "@/utils/chess";
import { findFen, getNodeAtPath } from "@/utils/treeReducer";
import {
  egressNotice,
  narrationTrust,
  renderNarration,
  showsAiEgress,
} from "@/utils/narrationTrust";
import RepertoireInfo from "./RepertoireInfo";

function fenInTree(fen: string, root: Parameters<typeof findFen>[1]): boolean {
  // findFen returns [] for "not found" but the root position's path is also
  // [], so test the root explicitly.
  return root.fen === fen || findFen(fen, root).length > 0;
}

type BlunderNarration = {
  narration: string;
  source?: string;
  grounded?: boolean;
  destination_label?: string | null;
};

interface PracticePanelProps {
  handoffFen?: string | null;
  handoffPgn?: string | null;
  handoffLoading?: boolean;
  handoffError?: string | null;
  /** White-POV centipawns for the handed position, forwarded to narration. */
  handoffEvalCp?: number | null;
}

function PracticePanel({
  handoffFen,
  handoffPgn,
  handoffLoading = false,
  handoffError = null,
  handoffEvalCp = null,
}: PracticePanelProps = {}) {
  const { t } = useTranslation();

  const store = useContext(TreeStateContext)!;
  const root = useStore(store, (s) => s.root);
  const headers = useStore(store, (s) => s.headers);
  const goToMove = useStore(store, (s) => s.goToMove);
  const setPracticePath = useStore(store, (s) => s.setPracticePath);
  const setTreeState = useStore(store, (s) => s.setState);
  const currentFen = useStore(store, (s) => s.currentNode().fen);

  const currentTab = useAtomValue(currentTabAtom);
  const tabFile = getTabFile(currentTab);
  const [resetModal, toggleResetModal] = useToggle();

  const [deck, setDeck] = useAtom(
    deckAtomFamily({
      file: tabFile?.path || "",
      game: getTabGameNumber(currentTab),
    }),
  );

  const [syncMessage, setSyncMessage] = useState<{
    added: number;
    removed: number;
  } | null>(null);
  const deckPositionsRef = useRef(deck.positions);
  deckPositionsRef.current = deck.positions;
  const lastSyncedTreeRef = useRef<string | null>(null);

  useEffect(() => {
    const treeFingerprint = JSON.stringify(root);
    if (lastSyncedTreeRef.current === treeFingerprint) return;

    const orientation = headers.orientation || "white";
    const start = headers.start || [];

    if (deckPositionsRef.current.length === 0) {
      const newDeck = buildFromTree(root, orientation, start);
      if (newDeck.length > 0) {
        setDeck({ positions: newDeck, logs: [] });
      }
    } else {
      // Sync existing deck with tree changes
      const { positions, added, removed } = syncDeck(
        deckPositionsRef.current,
        root,
        orientation,
        start,
      );
      if (added > 0 || removed > 0) {
        setDeck((prev) => ({ ...prev, positions }));
        setSyncMessage({ added, removed });
        setTimeout(() => setSyncMessage(null), 5000);
      }
    }
    lastSyncedTreeRef.current = treeFingerprint;
  }, [root, headers, setDeck]);

  const stats = getStats(deck.positions);

  const setInvisible = useSetAtom(currentInvisibleAtom);
  const setShowComments = useSetAtom(currentShowCommentsAtom);
  const setEvalOpen = useSetAtom(currentEvalOpenAtom);
  const [practiceState, setPracticeState] = useAtom(practiceStateAtom);

  // PR-B3: a position handed off from GameDetailPage (/practice?fen=...) can
  // only be practised when it resolves in the LOADED tree: the deck — and the
  // answer that scoring compares against — is built from that tree.
  //
  // Closing the practice gate: GameDetailPage also passes the gameId; the page
  // fetches that game's PGN and hands it to this panel. When the handed FEN is
  // absent from the loaded tree, load the game into the practice tree, orient
  // the deck to the side to move at that FEN, then drill the handed position.
  const handoffInTree = handoffFen ? fenInTree(handoffFen, root) : false;
  const handoffPlayable =
    !!handoffFen && handoffInTree && deck.positions.some((p) => p.fen === handoffFen);
  const [handoffLoadError, setHandoffLoadError] = useState<string | null>(null);
  const handoffAppliedRef = useRef<string | null>(null);
  const handoffPending =
    !!handoffFen &&
    !handoffInTree &&
    !handoffLoadError &&
    !handoffError &&
    (handoffLoading || !!handoffPgn);
  useEffect(() => {
    if (!handoffFen || handoffInTree || !handoffPgn) return;
    let cancelled = false;
    setHandoffLoadError(null);
    (async () => {
      try {
        const tree = await parsePGN(handoffPgn);
        if (cancelled) return;
        const turn: "white" | "black" = handoffFen.split(/\s+/)[1] === "b" ? "black" : "white";
        const nextHeaders = { ...tree.headers, orientation: turn };
        setDeck({ positions: buildFromTree(tree.root, turn, nextHeaders.start || []), logs: [] });
        setTreeState({ ...tree, headers: nextHeaders });
      } catch (e) {
        if (!cancelled) {
          setHandoffLoadError(e instanceof Error ? e.message : "Failed to load the game");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [handoffFen, handoffInTree, handoffPgn, setDeck, setTreeState]);

  const [sessionStats, setSessionStats] = useAtom(practiceSessionStatsAtom);
  const setCardStartTime = useSetAtom(practiceCardStartTimeAtom);
  const practiceAutoDifficulty = useAtomValue(practiceAutoDifficultyAtom);

  useEffect(() => {
    if (!handoffFen || !handoffPlayable) return;
    if (handoffAppliedRef.current === handoffFen) return;
    handoffAppliedRef.current = handoffFen;
    const path = findFen(handoffFen, root);
    goToMove(path);
    setPracticePath(path);
    setInvisible(true);
    setShowComments(false);
    setEvalOpen(false);
    setCardStartTime(Date.now());
    setPracticeState({ phase: "waiting", currentFen: handoffFen });
  }, [
    handoffFen,
    handoffPlayable,
    root,
    goToMove,
    setPracticePath,
    setInvisible,
    setShowComments,
    setEvalOpen,
    setCardStartTime,
    setPracticeState,
  ]);

  // Local narration state for blunder review (transient per-card)
  const backendBaseUrl = useAtomValue(backendBaseUrlAtom);
  const backendToken = useAtomValue(backendTokenAtom);
  const [blunderNarration, setBlunderNarration] = useState<BlunderNarration | null>(null);
  const [blunderNarrationLoading, setBlunderNarrationLoading] = useState(false);
  const [blunderNarrationError, setBlunderNarrationError] = useState<string | null>(null);
  // Idempotence guard for the wrong-move narration: a descriptor refresh or
  // token/URL atom churn must not re-POST the same wrong move. Cleared when
  // the phase leaves "incorrect" (including the 500 ms auto-advance).
  const lastNarrationKeyRef = useRef<string | null>(null);

  // Narration fetch effect: fires when user makes a wrong move
  useEffect(() => {
    if (practiceState.phase !== "incorrect") {
      lastNarrationKeyRef.current = null;
      setBlunderNarration(null);
      setBlunderNarrationError(null);
      return;
    }
    if (!practiceState.currentFen || !practiceState.playedMove || !practiceState.answer) {
      return;
    }

    // Use the live backend descriptor atoms (there is no backend-descriptor
    // localStorage key; the previous localStorage read always failed here).
    if (!backendBaseUrl || !backendToken) {
      setBlunderNarrationError("Backend descriptor not loaded");
      return;
    }
    const requestKey = [
      practiceState.currentFen,
      practiceState.playedMove,
      practiceState.answer,
      handoffEvalCp ?? "null",
    ].join("|");
    if (lastNarrationKeyRef.current === requestKey) return;
    lastNarrationKeyRef.current = requestKey;
    const baseUrl = backendBaseUrl;
    const token = backendToken;

    setBlunderNarrationLoading(true);
    setBlunderNarrationError(null);

    fetch(`${baseUrl}/v1/narration/explain`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        fen: practiceState.currentFen,
        move_san: practiceState.playedMove,
        eval_cp: handoffEvalCp,
        game_phase: "opening",
        context: `Blunder review: the user played ${practiceState.playedMove} but the correct move was ${practiceState.answer}. Explain why the played move was a mistake.`,
      }),
    })
      .then((r) => r.json())
      .then((d) => {
        if (d.narration) {
          setBlunderNarration({
            narration: d.narration,
            source: d.source,
            grounded: d.grounded,
            destination_label: d.destination_label,
          });
        } else setBlunderNarrationError("No narration in response");
      })
      .catch((e) => setBlunderNarrationError(String(e)))
      .finally(() => setBlunderNarrationLoading(false));
  }, [
    practiceState.phase,
    practiceState.currentFen,
    practiceState.playedMove,
    practiceState.answer,
    handoffEvalCp,
    backendBaseUrl,
    backendToken,
  ]);

  const newPractice = useCallback(
    (stats?: Partial<PracticeSessionStats>) => {
      if (deck.positions.length === 0) return;

      const currentMode = stats?.mode ?? sessionStats.mode;
      const remaining = stats?.remainingPositions ?? sessionStats.remainingPositions;

      let c: (typeof deck.positions)[0] | null | undefined;

      if (currentMode === "full") {
        if (remaining.length > 0) {
          c = deck.positions[remaining[0]];
        } else {
          c = null;
        }
      } else {
        c = getCardForReview(deck.positions);
      }

      if (!c) {
        setPracticeState({ phase: "idle" });
        setPracticePath(null);
        setInvisible(false);
        setShowComments(true);
        setEvalOpen(true);
        return;
      }
      const path = findFen(c.fen, root);
      goToMove(path);
      setPracticePath(path);
      setInvisible(true);
      setShowComments(false);
      setEvalOpen(false);
      setCardStartTime(Date.now());
      setPracticeState({ phase: "waiting", currentFen: c.fen });
    },
    [
      deck.positions,
      sessionStats.mode,
      sessionStats.remainingPositions,
      root,
      goToMove,
      setPracticePath,
      setInvisible,
      setShowComments,
      setEvalOpen,
      setCardStartTime,
      setPracticeState,
    ],
  );

  useEffect(() => {
    if (practiceState.phase === "correct") {
      if (sessionStats.mode === "full") {
        const timer = setTimeout(() => {
          const remainingPositions = sessionStats.remainingPositions.slice(1);
          setSessionStats((prev) => ({
            ...prev,
            remainingPositions,
            correct: prev.correct + 1,
            streak: prev.streak + 1,
            bestStreak: Math.max(prev.bestStreak, prev.streak + 1),
          }));
          newPractice({ remainingPositions, mode: "full" });
        }, 300);
        return () => clearTimeout(timer);
      } else if (practiceAutoDifficulty !== "none" && practiceState.positionIndex !== undefined) {
        const positionIndex = practiceState.positionIndex;
        const timer = setTimeout(() => {
          const card = deck.positions[positionIndex].card;
          const grade = Number(practiceAutoDifficulty) as 1 | 2 | 3 | 4;

          updateCardPerformance(setDeck, positionIndex, card, grade);
          setSessionStats((prev) => ({
            ...prev,
            correct: prev.correct + 1,
            streak: prev.streak + 1,
            bestStreak: Math.max(prev.bestStreak, prev.streak + 1),
          }));
          newPractice();
        }, 300);
        return () => clearTimeout(timer);
      }
    }
  }, [
    practiceState.phase,
    practiceState.positionIndex,
    sessionStats.mode,
    sessionStats.remainingPositions,
    newPractice,
    setSessionStats,
    practiceAutoDifficulty,
    deck.positions,
    setDeck,
  ]);

  function handleQualityRating(grade: 1 | 2 | 3 | 4) {
    if (practiceState.phase !== "correct" || practiceState.positionIndex === undefined) return;

    const { positionIndex } = practiceState;
    const card = deck.positions[positionIndex].card;

    updateCardPerformance(setDeck, positionIndex, card, grade);
    setSessionStats((prev) => ({
      ...prev,
      correct: prev.correct + 1,
      streak: prev.streak + 1,
      bestStreak: Math.max(prev.bestStreak, prev.streak + 1),
    }));
    newPractice();
  }

  function startPractice() {
    const stats: Partial<PracticeSessionStats> = {
      mode: "anki",
      remainingPositions: [],
      correct: 0,
      incorrect: 0,
      streak: 0,
      bestStreak: 0,
    };
    setSessionStats((prev) => ({ ...prev, ...stats }));
    newPractice(stats);
  }

  function startFullPractice() {
    const indices = deck.positions.map((_, i) => i);
    const stats: Partial<PracticeSessionStats> = {
      mode: "full",
      remainingPositions: indices,
      correct: 0,
      incorrect: 0,
      streak: 0,
      bestStreak: 0,
    };
    setSessionStats((prev) => ({ ...prev, ...stats }));
    newPractice(stats);
  }

  function skipCard() {
    if (sessionStats.mode === "full" && sessionStats.remainingPositions.length > 0) {
      const remainingPositions = sessionStats.remainingPositions.slice(1);
      setSessionStats((prev) => ({ ...prev, remainingPositions }));
      newPractice({ remainingPositions });
    } else {
      newPractice();
    }
  }

  useHotkeys("1", () => handleQualityRating(1), {
    enabled: practiceState.phase === "correct",
  });
  useHotkeys("2", () => handleQualityRating(2), {
    enabled: practiceState.phase === "correct",
  });
  useHotkeys("3", () => handleQualityRating(3), {
    enabled: practiceState.phase === "correct",
  });
  useHotkeys("4", () => handleQualityRating(4), {
    enabled: practiceState.phase === "correct",
  });
  useHotkeys("space", () => skipCard(), {
    enabled: practiceState.phase === "incorrect",
  });

  const [positionsOpen, setPositionsOpen] = useToggle();
  const [logsOpen, setLogsOpen] = useToggle();
  const [tab, setTab] = useAtom(currentPracticeTabAtom);

  return (
    <>
      <Tabs
        h="100%"
        orientation="vertical"
        placement="right"
        value={tab}
        onChange={(v) => setTab(v!)}
        style={{
          display: "flex",
        }}
      >
        <Tabs.List>
          <Tabs.Tab value="train">{t("Board.Practice.Train")}</Tabs.Tab>
          <Tabs.Tab value="build">{t("Board.Practice.Build")}</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="train" style={{ overflow: "hidden" }}>
          <Stack p="sm" gap="md">
            {handoffFen && handoffInTree && handoffPlayable && (
              <Alert icon={<IconInfoCircle />} color="blue">
                <Stack gap={4}>
                  <Text fz="sm" fw={500}>
                    Position handed off from game detail
                  </Text>
                  <Text fz="xs" ff="monospace">
                    {handoffFen}
                  </Text>
                </Stack>
              </Alert>
            )}
            {handoffFen && handoffInTree && !handoffPlayable && (
              <Alert icon={<IconInfoCircle />} color="yellow">
                <Stack gap={4}>
                  <Text fz="sm" fw={500}>
                    Position has no continuation to practise
                  </Text>
                  <Text fz="xs" ff="monospace">
                    {handoffFen}
                  </Text>
                  <Text fz="xs">
                    Practice scoring uses the next move in the loaded game, and this position has
                    none.
                  </Text>
                </Stack>
              </Alert>
            )}
            {handoffFen && !handoffInTree && handoffPending && (
              <Alert icon={<IconInfoCircle />} color="blue">
                <Stack gap={4}>
                  <Text fz="sm" fw={500}>
                    Loading game into the practice tree...
                  </Text>
                  <Text fz="xs" ff="monospace">
                    {handoffFen}
                  </Text>
                </Stack>
              </Alert>
            )}
            {handoffFen && !handoffInTree && !handoffPending && (
              <Alert icon={<IconInfoCircle />} color="yellow">
                <Stack gap={4}>
                  <Text fz="sm" fw={500}>
                    Position not in the loaded practice tree
                  </Text>
                  <Text fz="xs" ff="monospace">
                    {handoffFen}
                  </Text>
                  <Text fz="xs">
                    Practice is deck-based: this position cannot be practised here until its game is
                    loaded as the practice tree.
                  </Text>
                  {(handoffLoadError || handoffError) && (
                    <Text fz="xs" c="red">
                      {handoffLoadError || handoffError}
                    </Text>
                  )}
                </Stack>
              </Alert>
            )}
            {stats.total === 0 && (
              <Alert icon={<IconInfoCircle />}>
                <Stack gap="xs">
                  <Text fz="sm">{t("Board.Practice.NoPositionForTrain1")}</Text>
                  <Button variant="light" size="xs" onClick={() => setTab("build")}>
                    {t("Board.Practice.GoToBuild")}
                  </Button>
                </Stack>
              </Alert>
            )}
            {syncMessage && (
              <Alert
                title={t("Board.Practice.DeckSynced")}
                withCloseButton
                onClose={() => setSyncMessage(null)}
              >
                {syncMessage.added > 0 &&
                  t("Board.Practice.SyncAdded", {
                    count: syncMessage.added ?? 0,
                    number: formatNumber(syncMessage.added ?? 0),
                  })}
                {syncMessage.added > 0 && syncMessage.removed > 0 && " · "}
                {syncMessage.removed > 0 &&
                  t("Board.Practice.SyncRemoved", {
                    count: syncMessage.removed ?? 0,
                    number: formatNumber(syncMessage.removed ?? 0),
                  })}
              </Alert>
            )}
            {stats.total > 0 && (
              <>
                <Stack gap={4}>
                  <Group justify="space-between">
                    <Text fz="xs" fw={500}>
                      {t("Board.Practice.Progress")}
                    </Text>
                    <Text fz="xs" c="dimmed">
                      {Math.round((stats.practiced / stats.total) * 100)}%
                    </Text>
                  </Group>
                  <Progress.Root size="sm">
                    <Tooltip label={`${t("Board.Practice.Practiced")}: ${stats.practiced}`}>
                      <Progress.Section
                        value={(stats.practiced / stats.total) * 100}
                        color="blue"
                      />
                    </Tooltip>
                    <Tooltip label={`${t("Board.Practice.Due")}: ${stats.due}`}>
                      <Progress.Section value={(stats.due / stats.total) * 100} color="yellow" />
                    </Tooltip>
                    <Tooltip label={`${t("Board.Practice.Unseen")}: ${stats.unseen}`}>
                      <Progress.Section value={(stats.unseen / stats.total) * 100} color="gray" />
                    </Tooltip>
                  </Progress.Root>
                </Stack>

                <SimpleGrid cols={3} spacing="xs">
                  <Paper p="xs" withBorder radius="sm">
                    <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                      {t("Board.Practice.Practiced")}
                    </Text>
                    <Text fz="lg" fw={700} c="blue">
                      {stats.practiced}
                    </Text>
                  </Paper>
                  <Paper p="xs" withBorder radius="sm">
                    <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                      {t("Board.Practice.Due")}
                    </Text>
                    <Text fz="lg" fw={700} c="yellow">
                      {stats.due}
                    </Text>
                  </Paper>
                  <Paper p="xs" withBorder radius="sm">
                    <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                      {t("Board.Practice.Unseen")}
                    </Text>
                    <Text fz="lg" fw={700} c="dimmed">
                      {stats.unseen}
                    </Text>
                  </Paper>
                </SimpleGrid>

                {(practiceState.phase !== "idle" ||
                  sessionStats.correct > 0 ||
                  sessionStats.incorrect > 0) && (
                  <SimpleGrid cols={3} spacing="xs">
                    <Paper p="xs" withBorder radius="sm">
                      <Group gap={4} wrap="nowrap">
                        <ThemeIcon size="xs" color="green" variant="transparent">
                          <IconCheck size={12} />
                        </ThemeIcon>
                        <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                          {t("Board.Practice.SessionCorrect")}
                        </Text>
                      </Group>
                      <Text fz="lg" fw={700} c="green">
                        {sessionStats.correct}
                      </Text>
                    </Paper>
                    <Paper p="xs" withBorder radius="sm">
                      <Group gap={4} wrap="nowrap">
                        <ThemeIcon size="xs" color="red" variant="transparent">
                          <IconX size={12} />
                        </ThemeIcon>
                        <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                          {t("Board.Practice.SessionIncorrect")}
                        </Text>
                      </Group>
                      <Text fz="lg" fw={700} c="red">
                        {sessionStats.incorrect}
                      </Text>
                    </Paper>
                    <Paper p="xs" withBorder radius="sm">
                      <Group gap={4} wrap="nowrap">
                        {sessionStats.correct + sessionStats.incorrect > 0 ? (
                          <ThemeIcon size="xs" color="teal" variant="transparent">
                            <IconTarget size={12} />
                          </ThemeIcon>
                        ) : (
                          <ThemeIcon size="xs" color="orange" variant="transparent">
                            <IconFlame size={12} />
                          </ThemeIcon>
                        )}
                        <Text fz={10} tt="uppercase" c="dimmed" fw={600}>
                          {sessionStats.correct + sessionStats.incorrect > 0
                            ? t("Board.Practice.Accuracy")
                            : t("Board.Practice.Streak")}
                        </Text>
                      </Group>
                      <Text
                        fz="lg"
                        fw={700}
                        c={sessionStats.correct + sessionStats.incorrect > 0 ? "teal" : "orange"}
                      >
                        {sessionStats.correct + sessionStats.incorrect > 0
                          ? `${Math.round(
                              (sessionStats.correct /
                                (sessionStats.correct + sessionStats.incorrect)) *
                                100,
                            )}%`
                          : sessionStats.streak}
                      </Text>
                    </Paper>
                  </SimpleGrid>
                )}

                {practiceState.phase === "idle" && (
                  <Stack gap="sm">
                    {stats.due === 0 && stats.unseen === 0 ? (
                      <Paper p="sm" withBorder>
                        <Stack gap="xs" align="center">
                          <ThemeIcon size="xl" radius="xl" color="green" variant="light">
                            <IconCheck size={24} />
                          </ThemeIcon>
                          <Text ta="center" fw={500}>
                            {t("Board.Practice.PracticedAll1")}
                          </Text>
                          <Text ta="center" fz="sm" c="dimmed">
                            {t("Board.Practice.PracticedAll2")}{" "}
                            {dayjs(stats.nextDue).format("MMM D, HH:mm")}
                          </Text>
                        </Stack>
                      </Paper>
                    ) : (
                      <Button
                        size="md"
                        variant="light"
                        fullWidth
                        onClick={startPractice}
                        leftSection={<IconTarget size={20} />}
                        justify="space-between"
                        rightSection={
                          <Badge size="sm" variant="white" color="blue">
                            {stats.due + stats.unseen}
                          </Badge>
                        }
                      >
                        {t("Board.Practice.StartPractice")}
                      </Button>
                    )}
                    <Button
                      size="md"
                      variant="light"
                      color="gray"
                      fullWidth
                      onClick={startFullPractice}
                      leftSection={<IconBook size={20} />}
                      justify="space-between"
                      rightSection={
                        <Badge size="sm" variant="white" color="gray">
                          {deck.positions.length}
                        </Badge>
                      }
                    >
                      {t("Board.Practice.PracticeFullRepertoire")}
                    </Button>
                  </Stack>
                )}

                {practiceState.phase === "waiting" && (
                  <Paper p="sm" withBorder>
                    {practiceState.currentFen && currentFen !== practiceState.currentFen ? (
                      <Stack gap="xs" align="center">
                        <Text ta="center" fz="sm" c="dimmed">
                          {t("Board.Practice.NotOnPosition")}
                        </Text>
                        <Button
                          variant="light"
                          size="xs"
                          leftSection={<IconArrowBack size={14} />}
                          onClick={() => {
                            goToMove(findFen(practiceState.currentFen!, root));
                            setInvisible(true);
                          }}
                        >
                          {t("Board.Practice.GoBackToPosition")}
                        </Button>
                      </Stack>
                    ) : (
                      <Group gap="xs" justify="center">
                        <Text ta="center" fz="sm" c="dimmed">
                          {t("Board.Practice.MakeYourMove")}
                        </Text>
                        <Button
                          variant="light"
                          size="compact-xs"
                          color="red"
                          onClick={() => {
                            setPracticeState({ phase: "idle" });
                            setPracticePath(null);
                            setInvisible(false);
                            setShowComments(true);
                            setEvalOpen(true);
                            setSessionStats({
                              mode: "anki",
                              remainingPositions: [],
                              correct: 0,
                              incorrect: 0,
                              streak: 0,
                              bestStreak: 0,
                            });
                          }}
                        >
                          {t("Common.Stop")}
                        </Button>
                      </Group>
                    )}
                  </Paper>
                )}

                {practiceState.phase === "correct" && sessionStats.mode !== "full" && (
                  <QualityRatingPanel
                    onRate={handleQualityRating}
                    card={
                      practiceState.positionIndex !== undefined
                        ? deck.positions[practiceState.positionIndex].card
                        : undefined
                    }
                    timeTaken={practiceState.timeTaken}
                  />
                )}

                {practiceState.phase === "incorrect" && (
                  <Paper p="sm" withBorder>
                    <Stack gap="xs" align="center">
                      <Group gap="xs">
                        <ThemeIcon size="md" color="red" variant="light" radius="xl">
                          <IconX size={16} />
                        </ThemeIcon>
                        <Text fw={500} c="red">
                          {t("Common.Incorrect")}
                        </Text>
                      </Group>
                      <Text fz="sm" c="dimmed">
                        {t("Board.Practice.CorrectMoveWas", {
                          move: practiceState.answer,
                        })}
                      </Text>
                      {blunderNarrationLoading && <Loader size="sm" />}
                      {blunderNarrationError && (
                        <Text fz="xs" c="red">
                          {blunderNarrationError}
                        </Text>
                      )}
                      {blunderNarration && (
                        <Stack gap={4} align="flex-start">
                          <Badge
                            size="sm"
                            variant="light"
                            color={narrationTrust(blunderNarration).color}
                          >
                            {narrationTrust(blunderNarration).label}
                          </Badge>
                          {showsAiEgress(blunderNarration) && (
                            <Text fz="xs" c="dimmed">
                              {egressNotice(blunderNarration.destination_label)}
                            </Text>
                          )}
                          <Text
                            fz="sm"
                            style={{ lineHeight: 1.6, whiteSpace: "pre-wrap", textAlign: "left" }}
                          >
                            {renderNarration(blunderNarration.narration)}
                          </Text>
                        </Stack>
                      )}
                      <Button variant="light" size="sm" onClick={skipCard}>
                        {t("Board.Practice.NextPosition")}
                      </Button>
                    </Stack>
                  </Paper>
                )}

                <Divider />

                <Group gap="xs">
                  <Button variant="subtle" size="xs" onClick={() => setPositionsOpen(true)}>
                    {t("Board.Practice.ShowAll")}
                  </Button>
                  <Button variant="subtle" size="xs" onClick={() => setLogsOpen(true)}>
                    {t("Board.Practice.ShowLogs")}
                  </Button>
                  <Button variant="subtle" size="xs" color="red" onClick={() => toggleResetModal()}>
                    {t("Common.Reset")}
                  </Button>
                </Group>
              </>
            )}
          </Stack>
        </Tabs.Panel>

        <Tabs.Panel value="build" style={{ overflow: "hidden" }}>
          <RepertoireInfo />
        </Tabs.Panel>
      </Tabs>

      <ConfirmModal
        title={t("Board.Practice.Reset.Title")}
        description={t("Board.Practice.Reset.Description", {
          name: tabFile?.name,
        })}
        opened={resetModal}
        onClose={toggleResetModal}
        onConfirm={() => {
          const cards = buildFromTree(root, headers.orientation || "white", headers.start || []);
          setDeck({ positions: cards, logs: [] });
          setPracticeState({ phase: "idle" });
          setPracticePath(null);
          setInvisible(false);
          setShowComments(true);
          setEvalOpen(true);
          setSessionStats({
            mode: "anki",
            remainingPositions: [],
            correct: 0,
            incorrect: 0,
            streak: 0,
            bestStreak: 0,
          });
          toggleResetModal();
        }}
        confirmLabel={t("Common.Reset")}
      />
      {positionsOpen && (
        <PositionsModal open={positionsOpen} setOpen={setPositionsOpen} deck={deck} />
      )}
      <LogsModal open={logsOpen} setOpen={setLogsOpen} logs={deck.logs} />
    </>
  );
}

function QualityRatingPanel({
  onRate,
  card,
  timeTaken,
}: {
  onRate: (grade: 1 | 2 | 3 | 4) => void;
  card?: import("ts-fsrs").Card;
  timeTaken?: number;
}) {
  const { t } = useTranslation();
  const reviewTimes = card ? getNextReviewTimes(card) : null;

  return (
    <Paper p="sm" withBorder>
      <Stack gap="sm" align="center">
        <Group gap="xs">
          <ThemeIcon size="md" color="green" variant="light" radius="xl">
            <IconCheck size={16} />
          </ThemeIcon>
          <Text fw={500} c="green">
            {t("Board.Practice.Correct")}
          </Text>
          {timeTaken !== undefined && (
            <Text fz="xs" c="dimmed">
              ({(timeTaken / 1000).toFixed(1)}s)
            </Text>
          )}
        </Group>
        <Text fz="sm" c="dimmed">
          {t("Board.Practice.HowDifficult")}
        </Text>
        <SimpleGrid cols={4} spacing="xs" style={{ width: "100%" }}>
          <Tooltip label={t("Board.Practice.AgainHint")}>
            <Button
              color="red"
              variant="light"
              size="compact-md"
              onClick={() => onRate(1)}
              style={{ height: "auto", padding: "4px 0" }}
            >
              <Stack gap={0} align="center">
                <Text fz="xs" fw={600}>
                  {t("Board.Practice.Again")}
                </Text>
                <Text fz={10} c="dimmed">
                  {reviewTimes ? formatReviewInterval(reviewTimes[1]) : ""}
                </Text>
              </Stack>
            </Button>
          </Tooltip>
          <Tooltip label={t("Board.Practice.HardHint")}>
            <Button
              color="orange"
              variant="light"
              size="compact-md"
              onClick={() => onRate(2)}
              style={{ height: "auto", padding: "4px 0" }}
            >
              <Stack gap={0} align="center">
                <Text fz="xs" fw={600}>
                  {t("Board.Practice.Hard")}
                </Text>
                <Text fz={10} c="dimmed">
                  {reviewTimes ? formatReviewInterval(reviewTimes[2]) : ""}
                </Text>
              </Stack>
            </Button>
          </Tooltip>
          <Tooltip label={t("Board.Practice.GoodHint")}>
            <Button
              color="blue"
              variant="light"
              size="compact-md"
              onClick={() => onRate(3)}
              style={{ height: "auto", padding: "4px 0" }}
            >
              <Stack gap={0} align="center">
                <Text fz="xs" fw={600}>
                  {t("Board.Practice.Good")}
                </Text>
                <Text fz={10} c="dimmed">
                  {reviewTimes ? formatReviewInterval(reviewTimes[3]) : ""}
                </Text>
              </Stack>
            </Button>
          </Tooltip>
          <Tooltip label={t("Board.Practice.EasyHint")}>
            <Button
              color="green"
              variant="light"
              size="compact-md"
              onClick={() => onRate(4)}
              style={{ height: "auto", padding: "4px 0" }}
            >
              <Stack gap={0} align="center">
                <Text fz="xs" fw={600}>
                  {t("Board.Practice.Easy")}
                </Text>
                <Text fz={10} c="dimmed">
                  {reviewTimes ? formatReviewInterval(reviewTimes[4]) : ""}
                </Text>
              </Stack>
            </Button>
          </Tooltip>
        </SimpleGrid>
        <Text fz={10} c="dimmed">
          {t("Board.Practice.KeyboardHint")}
        </Text>
      </Stack>
    </Paper>
  );
}

function PositionsModal({
  open,
  setOpen,
  deck,
}: {
  open: boolean;
  setOpen: (open: boolean) => void;
  deck: PracticeData;
}) {
  const { t } = useTranslation();

  const store = useContext(TreeStateContext)!;
  const root = useStore(store, (s) => s.root);
  const goToMove = useStore(store, (s) => s.goToMove);
  return (
    <Modal
      opened={open}
      onClose={() => setOpen(false)}
      size="xl"
      title={<b>{t("Board.Practice.Positions")}</b>}
    >
      {deck.positions.length === 0 && <Text>{t("Board.Practice.NoPositionsYet")}</Text>}
      <SimpleGrid cols={2}>
        {deck.positions.map((c) => {
          const position = findFen(c.fen, root);
          const node = getNodeAtPath(root, position);
          return (
            <Card key={c.fen}>
              <Text>
                {Math.floor(node.halfMoves / 2) + 1}
                {node.halfMoves % 2 === 0 ? ". " : "... "}
                {c.answer}
              </Text>
              <Divider my="xs" />
              <Group justify="space-between">
                <Stack>
                  <Text tt="uppercase" fw="bold" fz="sm">
                    {t("Board.Practice.Status")}
                  </Text>
                  <Badge
                    color={c.card.reps === 0 ? "gray" : c.card.due < new Date() ? "yellow" : "blue"}
                  >
                    {c.card.reps === 0
                      ? t("Board.Practice.Unseen")
                      : c.card.due < new Date()
                        ? t("Board.Practice.Due")
                        : t("Board.Practice.Practiced")}
                  </Badge>
                </Stack>
                <Stack>
                  <Text tt="uppercase" fw="bold" fz="sm">
                    {t("Board.Practice.Due")}
                  </Text>
                  <Text>{formatDate(c.card.due)}</Text>
                </Stack>
                <ActionIcon
                  variant="subtle"
                  onClick={() => {
                    goToMove(position);
                    setOpen(false);
                  }}
                >
                  <IconArrowRight />
                </ActionIcon>
              </Group>
            </Card>
          );
        })}
      </SimpleGrid>
    </Modal>
  );
}

function LogsModal({
  open,
  setOpen,
  logs,
}: {
  open: boolean;
  setOpen: (open: boolean) => void;
  logs: PracticeData["logs"];
}) {
  const { t } = useTranslation();
  const store = useContext(TreeStateContext)!;
  const root = useStore(store, (s) => s.root);
  const goToMove = useStore(store, (s) => s.goToMove);
  return (
    <Modal
      opened={open}
      onClose={() => setOpen(false)}
      size="xl"
      title={<b>{t("Board.Practice.Logs")}</b>}
    >
      <SimpleGrid cols={2}>
        {logs.length === 0 && <Text>{t("Board.Practice.NoLogsYet")}</Text>}
        {logs.map((log) => {
          const position = findFen(log.fen, root);
          const node = getNodeAtPath(root, position);

          return (
            <Card key={log.fen}>
              <Text>
                {Math.floor(node.halfMoves / 2) + 1}
                {node.halfMoves % 2 === 0 ? ". " : "... "}
                {node.san}
              </Text>

              <Divider my="xs" />
              <Group justify="space-between">
                <Stack>
                  <Text tt="uppercase" fw="bold" fz="sm">
                    {t("Board.Practice.Rating")}
                  </Text>
                  <Badge
                    color={
                      log.rating === 1
                        ? "red"
                        : log.rating === 2
                          ? "orange"
                          : log.rating === 3
                            ? "blue"
                            : "green"
                    }
                  >
                    {log.rating === 1
                      ? t("Board.Practice.Again")
                      : log.rating === 2
                        ? t("Board.Practice.Hard")
                        : log.rating === 3
                          ? t("Board.Practice.Good")
                          : t("Board.Practice.Easy")}
                  </Badge>
                </Stack>
                <Stack>
                  <Text tt="uppercase" fw="bold" fz="sm">
                    {t("Common.Date")}
                  </Text>
                  <Text>{formatDate(log.due)}</Text>
                </Stack>
                <ActionIcon
                  variant="subtle"
                  onClick={() => {
                    goToMove(position);
                    setOpen(false);
                  }}
                >
                  <IconArrowRight />
                </ActionIcon>
              </Group>
            </Card>
          );
        })}
      </SimpleGrid>
    </Modal>
  );
}

export default PracticePanel;
