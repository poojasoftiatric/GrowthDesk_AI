import {
  BarChart3,
  BookOpen,
  Clapperboard,
  Compass,
  GitPullRequest,
  Megaphone,
  MessageSquareText,
  Settings,
  Users,
  type LucideIcon,
} from "lucide-react";

export type NavSectionId = "studio" | "partnerships" | "intelligence";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  section: NavSectionId;
  description: string;
}

export interface NavSection {
  id: NavSectionId;
  label: string;
  items: NavItem[];
}

export const PRIMARY_NAV_ITEMS: NavItem[] = [
  {
    label: "Studio Overview",
    href: "/dashboard",
    icon: Compass,
    section: "studio",
    description: "Creative production pulse, editorial review queue, and organic growth.",
  },
  {
    label: "Content Pipeline",
    href: "/pipeline",
    icon: GitPullRequest,
    section: "studio",
    description: "Editorial approval queues, revision history, creator handoff, and deliverable deadlines.",
  },
  {
    label: "Content Studio",
    href: "/content",
    icon: Clapperboard,
    section: "studio",
    description: "Organic video concepts, hooks, scripts, editorial review, and creative tasks.",
  },
  {
    label: "Campaigns",
    href: "/campaigns",
    icon: Megaphone,
    section: "partnerships",
    description: "Campaign briefs, creative deliverables, budgets, and organic sprints.",
  },
  {
    label: "Creators",
    href: "/creators",
    icon: Users,
    section: "partnerships",
    description: "Creator community roster, partnerships, engagement, and deliverables.",
  },
  {
    label: "Knowledge Hub",
    href: "/knowledge",
    icon: BookOpen,
    section: "partnerships",
    description: "Brand voice playbooks, product messaging, and creative guidelines.",
  },
  {
    label: "AI Assistant",
    href: "/assistant",
    icon: MessageSquareText,
    section: "intelligence",
    description: "Brand-grounded strategist with explicit approval before workspace changes.",
  },
  {
    label: "Analytics",
    href: "/analytics",
    icon: BarChart3,
    section: "intelligence",
    description: "Content pipeline throughput, creator mix, and attributed growth metrics.",
  },
  {
    label: "Settings",
    href: "/settings",
    icon: Settings,
    section: "intelligence",
    description: "Workspace membership, sample data transparency, and service readiness.",
  },
];

export const NAV_SECTIONS: NavSection[] = [
  {
    id: "studio",
    label: "Creative Operations",
    items: PRIMARY_NAV_ITEMS.filter((item) => item.section === "studio"),
  },
  {
    id: "partnerships",
    label: "Campaigns & Community",
    items: PRIMARY_NAV_ITEMS.filter((item) => item.section === "partnerships"),
  },
  {
    id: "intelligence",
    label: "Intelligence & Admin",
    items: PRIMARY_NAV_ITEMS.filter((item) => item.section === "intelligence"),
  },
];

export function resolveNavMeta(pathname: string): NavItem {
  return (
    PRIMARY_NAV_ITEMS.find(
      (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
    ) ?? PRIMARY_NAV_ITEMS[0]!
  );
}
