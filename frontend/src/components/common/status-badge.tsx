import { Badge, type BadgeProps } from "@/components/ui/badge";
import { humanizeEnum } from "@/lib/utils/format";

type StatusVariant = NonNullable<BadgeProps["variant"]>;

const STATUS_VARIANTS: Record<string, StatusVariant> = {
  active: "success",
  approved: "success",
  indexed: "success",
  connected: "success",
  confirmed: "success",
  completed: "info",
  published: "info",
  done: "success",
  configured: "info",
  in_review: "warning",
  indexing: "warning",
  processing: "warning",
  outreach: "warning",
  paused: "warning",
  pending: "warning",
  pending_upload: "warning",
  uploaded: "info",
  ready_for_indexing: "info",
  in_progress: "info",
  briefed: "info",
  draft: "neutral",
  assigned: "neutral",
  prospect: "neutral",
  todo: "neutral",
  archived: "neutral",
  not_configured: "neutral",
  failed: "danger",
  rejected: "danger",
  expired: "danger",
  unavailable: "danger",
  cancelled: "danger",
};

interface StatusBadgeProps {
  status: string;
  label?: string;
  className?: string;
}

export function StatusBadge({ status, label, className }: StatusBadgeProps) {
  const variant = STATUS_VARIANTS[status.toLowerCase()] ?? "neutral";
  return (
    <Badge variant={variant} className={className}>
      {label ?? humanizeEnum(status)}
    </Badge>
  );
}
