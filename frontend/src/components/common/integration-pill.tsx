import type { IntegrationState } from "@/types/api";
import { cn } from "@/lib/utils/cn";

const DOT_COLOR: Record<IntegrationState, string> = {
  connected: "bg-[#2d6a4f]",
  configured: "bg-[#2c5e73]",
  not_configured: "bg-[#a39a8e]",
  unavailable: "bg-[#a32920]",
};

const LABEL_MAP: Record<IntegrationState, string> = {
  connected: "Connected",
  configured: "Ready",
  not_configured: "Not connected",
  unavailable: "Unavailable",
};

interface IntegrationPillProps {
  name: string;
  state: IntegrationState;
  hint?: string | null;
}

export function IntegrationPill({ name, state, hint }: IntegrationPillProps) {
  return (
    <div
      title={hint ?? undefined}
      className="inline-flex items-center gap-2 rounded-md border border-border bg-[#faf8f4] px-2.5 py-1 text-xs"
    >
      <span className={cn("h-2 w-2 rounded-full", DOT_COLOR[state])} aria-hidden="true" />
      <span className="font-medium text-foreground">{name}</span>
      <span className="text-muted-foreground">{LABEL_MAP[state]}</span>
    </div>
  );
}
