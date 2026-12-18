import type { DeliverableStatus } from "../../types/api.ts";

export type DeadlineUrgency = "overdue" | "due_today" | "upcoming" | "scheduled" | "completed";

export interface DeadlineInfo {
  urgency: DeadlineUrgency;
  label: string;
  daysDelta: number;
}

export function computeDeadlineInfo(
  dueDateStr: string | null | undefined,
  status: string,
  referenceDate: Date = new Date(),
): DeadlineInfo | null {
  if (!dueDateStr) return null;

  const isClosed = status === "published" || status === "done" || status === "cancelled";
  const parsed = new Date(`${dueDateStr.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(parsed.getTime())) return null;

  const today = new Date(
    referenceDate.getFullYear(),
    referenceDate.getMonth(),
    referenceDate.getDate(),
  );
  const diffDays = Math.round((parsed.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));

  if (isClosed) {
    return { urgency: "completed", label: "Completed", daysDelta: diffDays };
  }
  if (diffDays < 0) {
    const overdueDays = Math.abs(diffDays);
    return {
      urgency: "overdue",
      label: `Overdue ${overdueDays}d`,
      daysDelta: diffDays,
    };
  }
  if (diffDays === 0) {
    return { urgency: "due_today", label: "Due today", daysDelta: 0 };
  }
  if (diffDays <= 7) {
    return { urgency: "upcoming", label: `Due in ${diffDays}d`, daysDelta: diffDays };
  }
  return { urgency: "scheduled", label: `Due ${dueDateStr.slice(0, 10)}`, daysDelta: diffDays };
}

export interface DeliverableTransitionOption {
  nextStatus: DeliverableStatus;
  label: string;
  tone: "primary" | "outline" | "warning";
}

// Mirrors ALLOWED_DELIVERABLE_TRANSITIONS in backend/app/services/campaign_service.py
export const DELIVERABLE_TRANSITIONS: Record<DeliverableStatus, DeliverableTransitionOption[]> = {
  assigned: [{ nextStatus: "briefed", label: "Mark Briefed", tone: "primary" }],
  briefed: [
    { nextStatus: "in_review", label: "Submit for Review", tone: "primary" },
    { nextStatus: "assigned", label: "Return to Assigned", tone: "outline" },
  ],
  in_review: [
    { nextStatus: "published", label: "Approve & Complete", tone: "primary" },
    { nextStatus: "briefed", label: "Request Revision", tone: "warning" },
  ],
  published: [],
};

export function describeDeliverableStage(status: DeliverableStatus): string {
  switch (status) {
    case "assigned":
      return "Assigned (pending brief handoff)";
    case "briefed":
      return "Briefed / In production";
    case "in_review":
      return "Submitted (in review)";
    case "published":
      return "Production complete (does not publish to external social channels)";
  }
}

export function formatActorReference(
  actorUserId: string | null | undefined,
  currentUserId: string | null | undefined,
  currentUserName: string | null | undefined,
): string {
  if (!actorUserId) return "System / Demo seed";
  if (currentUserId && actorUserId === currentUserId) {
    return currentUserName ? `${currentUserName} (You)` : "You";
  }
  return `Team member (${actorUserId.slice(0, 8)})`;
}
