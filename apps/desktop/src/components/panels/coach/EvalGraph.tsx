"use no memo";

import { Box, Card, Text, Title } from "@mantine/core";
import { useAtomValue } from "jotai";
import { useEffect, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceDot,
  ResponsiveContainer,
} from "recharts";
import {
  backendBaseUrlAtom,
  backendTokenAtom,
  blunderResultAtom,
  BLUNDER_COLORS,
} from "@/state/atoms/coach";
import { toDisplayEvalPoint, type DisplayEvalPoint, type WireEvalPoint } from "@/utils/evalPoints";

type ChartPoint = DisplayEvalPoint & { display_score: number };

/** Custom tooltip showing move details on hover. */
function EvalTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: Array<{ payload: ChartPoint }>;
}) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <Card withBorder p="xs" style={{ fontSize: 12 }}>
      <Text size="xs" fw={700}>
        Ply {d.ply}: {d.move_san || "starting"}
      </Text>
      <Text size="xs" c={d.score_cp_white >= 0 ? "green" : "red"}>
        {d.is_mate ? (d.score_cp_white >= 0 ? "Mate" : "-Mate") : `${String(d.display_score)}cp`}
      </Text>
    </Card>
  );
}

export default function EvalGraph({ gameId }: { gameId?: string | null }) {
  const baseUrl = useAtomValue(backendBaseUrlAtom);
  const token = useAtomValue(backendTokenAtom);
  const blunderResult = useAtomValue(blunderResultAtom);
  const [points, setPoints] = useState<WireEvalPoint[] | null>(null);

  useEffect(() => {
    if (!baseUrl || !token || !gameId) {
      setPoints(null);
      return;
    }
    let cancelled = false;
    const fetchGraph = async () => {
      try {
        // GET /v1/games/{id}/eval-graph returns list[EvalPoint] directly
        // (ply, score_cp, score_mate, move_san, classification).
        const resp = await fetch(`${baseUrl}/v1/games/${gameId}/eval-graph`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!cancelled && resp.ok) {
          const data: unknown = await resp.json();
          setPoints(Array.isArray(data) ? (data as WireEvalPoint[]) : null);
        } else if (!cancelled) {
          setPoints(null);
        }
      } catch {
        if (!cancelled) setPoints(null);
      }
    };
    fetchGraph();
    return () => {
      cancelled = true;
    };
  }, [baseUrl, token, gameId]);

  if (!points || points.length < 2) return null;

  // Display points are White POV (the wire scores are side-to-move POV).
  const displayPoints = points.map(toDisplayEvalPoint);

  // Find blunder positions from blunderResult for overlay markers
  const blunderPlies = new Map<number, string>();
  if (blunderResult?.blunders) {
    for (const b of blunderResult.blunders) {
      blunderPlies.set(b.ply, b.classification);
    }
  }

  // Clamp extreme values for readable Y-axis (cap +-1000 cp)
  const chartData: ChartPoint[] = displayPoints.map((p) => ({
    ...p,
    display_score: Math.max(-1000, Math.min(1000, p.score_cp_white)),
  }));

  // Build blunder markers
  const blunderDots = chartData
    .filter((p) => blunderPlies.has(p.ply))
    .map((p) => (
      <ReferenceDot
        key={p.ply}
        x={p.ply}
        y={p.display_score}
        r={5}
        fill={BLUNDER_COLORS[blunderPlies.get(p.ply)!] ?? "gray"}
        stroke="white"
        strokeWidth={2}
      />
    ));

  return (
    <Card withBorder>
      <Title order={4} mb="sm">
        Evaluation Curve
      </Title>
      <Box style={{ width: "100%", height: 220 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={chartData} margin={{ top: 5, right: 20, bottom: 5, left: 10 }}>
            <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
            <XAxis
              dataKey="ply"
              label={{ value: "Ply", position: "insideBottomRight", offset: -5 }}
              tick={{ fontSize: 11 }}
            />
            <YAxis
              domain={[
                (dataMin: number) => Math.min(dataMin, -100),
                (dataMax: number) => Math.max(dataMax, 100),
              ]}
              tick={{ fontSize: 11 }}
              label={{ value: "cp (White)", angle: -90, position: "insideLeft" }}
            />
            <Tooltip content={<EvalTooltip />} />
            <Line
              type="monotone"
              dataKey="display_score"
              stroke="#228be6"
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4 }}
            />
            {blunderDots}
          </LineChart>
        </ResponsiveContainer>
      </Box>
    </Card>
  );
}
