import { TreeStateProvider } from "@/components/common/TreeStateContext";
import PracticePanel from "@/components/panels/practice/PracticePanel";
import { parseHandoff } from "@/utils/handoff";

export default function PracticePage() {
  // GameDetailPage -> Practice handoff (PR-B3): /practice?fen=...
  const { fen } = parseHandoff(typeof window !== "undefined" ? window.location.search : "");
  return (
    <TreeStateProvider id="practice">
      <PracticePanel handoffFen={fen} />
    </TreeStateProvider>
  );
}
