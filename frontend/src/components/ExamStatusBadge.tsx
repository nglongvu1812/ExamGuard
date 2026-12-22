import { CheckCircle2, CircleDashed, Eye, Inbox, PauseCircle, Radio, Users, XCircle, type LucideIcon } from "lucide-react";
import { examStatusLabel } from "../lib/examStatus";
import { StatusBadge, type BadgeTone } from "./StatusBadge";

const LOOKS: Record<string, [BadgeTone, LucideIcon]> = {
  WAITING: ["info", Users],
  RUNNING: ["success", Radio],
  CLOSED: ["warning", Inbox],
  REVIEWED: ["primary", Eye],
  PUBLISHED: ["success", CheckCircle2],
  CANCELLED: ["neutral", XCircle],
};

/** The same colour, icon and words for an exam's state on every page. */
export function ExamStatusBadge({ status, isPaused = false }: { status: string; isPaused?: boolean }) {
  const paused = status === "RUNNING" && isPaused;
  const [tone, Icon] = paused ? (["warning", PauseCircle] as const) : LOOKS[status] ?? ["neutral", CircleDashed];
  return (
    <StatusBadge
      tone={tone}
      label={examStatusLabel(status, isPaused)}
      icon={<Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />}
    />
  );
}
