"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  CheckSquare,
  Clapperboard,
  Clock,
  FileCheck2,
  GitPullRequest,
  Plus,
  Send,
  UserCheck,
  Users,
} from "lucide-react";
import { toast } from "sonner";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { inferFormatBadgeLabel } from "@/features/content/video-studio-utils";
import { EditorialReviewDialog } from "@/features/pipeline/editorial-review-dialog";
import {
  computeDeadlineInfo,
  DELIVERABLE_TRANSITIONS,
  describeDeliverableStage,
  formatActorReference,
} from "@/features/pipeline/pipeline-utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, campaignsApi, contentApi, creatorsApi } from "@/lib/api/client";
import { formatCurrency, formatDate, formatDateTime, humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type {
  CampaignCreatorRead,
  ContentRead,
  ContentStatus,
  DeliverableStatus,
} from "@/types/api";

interface DeliverableWithCampaign extends CampaignCreatorRead {
  campaignName: string;
  campaignOrigin: "demo_seed" | "user_created";
}

function DeadlinePill({ dueDate, status }: { dueDate: string | null | undefined; status: string }) {
  const info = computeDeadlineInfo(dueDate, status);
  if (!info) return null;
  const variant =
    info.urgency === "overdue"
      ? "danger"
      : info.urgency === "due_today" || info.urgency === "upcoming"
        ? "warning"
        : info.urgency === "completed"
          ? "success"
          : "neutral";
  return (
    <Badge variant={variant} className="text-[11px] tabular-nums">
      {info.urgency === "overdue" ? (
        <AlertTriangle className="h-3 w-3" aria-hidden="true" />
      ) : (
        <Clock className="h-3 w-3" aria-hidden="true" />
      )}
      {info.label}
    </Badge>
  );
}

export function PipelineView() {
  const queryClient = useQueryClient();
  const { activeWorkspace, session } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const currentUserId = session?.user.id ?? null;
  const currentUserName = session?.user.full_name ?? null;
  const isWorkspaceAdmin =
    activeWorkspace?.member_role === "admin" || session?.user.role === "admin";

  const [mainTab, setMainTab] = React.useState<"editorial" | "deliverables" | "tasks">("editorial");
  const [editorialView, setEditorialView] = React.useState<"board" | "list">("board");
  const [statusFilter, setStatusFilter] = React.useState<string>("all");
  const [campaignFilter, setCampaignFilter] = React.useState<string>("all");
  const [searchQuery, setSearchQuery] = React.useState("");

  // Deliverable filters
  const [delivStatusFilter, setDelivStatusFilter] = React.useState<string>("all");
  const [delivDeadlineFilter, setDelivDeadlineFilter] = React.useState<string>("all");
  const [delivCampaignFilter, setDelivCampaignFilter] = React.useState<string>("all");
  const [delivCreatorFilter, setDelivCreatorFilter] = React.useState<string>("all");

  // Active modals
  const [reviewItem, setReviewItem] = React.useState<ContentRead | null>(null);
  const [handoffOpen, setHandoffOpen] = React.useState(false);
  const [handoffCampaignId, setHandoffCampaignId] = React.useState<string>("");
  const [handoffCreatorId, setHandoffCreatorId] = React.useState<string>("");
  const [handoffDeliverable, setHandoffDeliverable] = React.useState<string>("");
  const [handoffFee, setHandoffFee] = React.useState<string>("1500");
  const [handoffDueDate, setHandoffDueDate] = React.useState<string>(() => {
    const d = new Date();
    d.setDate(d.getDate() + 10);
    return d.toISOString().slice(0, 10);
  });

  // Queries
  const contentQuery = useQuery({
    queryKey: ["pipeline-contents", workspaceId, statusFilter, campaignFilter, searchQuery],
    queryFn: ({ signal }) =>
      contentApi.list(
        workspaceId,
        {
          status: statusFilter === "all" ? undefined : (statusFilter as ContentStatus),
          campaign_id: campaignFilter === "all" ? undefined : campaignFilter,
          search: searchQuery.trim() || undefined,
          page: 1,
          page_size: 50,
        },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const campaignsQuery = useQuery({
    queryKey: ["pipeline-campaigns", workspaceId],
    queryFn: ({ signal }) => campaignsApi.list(workspaceId, { page: 1, page_size: 30 }, signal),
    enabled: Boolean(workspaceId),
  });

  const creatorsQuery = useQuery({
    queryKey: ["pipeline-creators", workspaceId],
    queryFn: ({ signal }) => creatorsApi.list(workspaceId, { page: 1, page_size: 50 }, signal),
    enabled: Boolean(workspaceId),
  });

  const tasksQuery = useQuery({
    queryKey: ["pipeline-tasks", workspaceId],
    queryFn: ({ signal }) => contentApi.listTasks(workspaceId, { page: 1, page_size: 50 }, signal),
    enabled: Boolean(workspaceId),
  });

  const campaigns = React.useMemo(
    () => campaignsQuery.data?.items ?? [],
    [campaignsQuery.data?.items],
  );

  const deliverablesQuery = useQuery({
    queryKey: ["pipeline-deliverables", workspaceId, campaigns.map((c) => c.id).join(",")],
    queryFn: async ({ signal }) => {
      if (campaigns.length === 0) return [] as DeliverableWithCampaign[];
      const details = await Promise.all(
        campaigns.slice(0, 12).map((c) => campaignsApi.getDetail(workspaceId, c.id, signal)),
      );
      const list: DeliverableWithCampaign[] = [];
      for (const camp of details) {
        for (const a of camp.creator_assignments) {
          list.push({
            ...a,
            campaignName: camp.name,
            campaignOrigin: camp.data_origin,
          });
        }
      }
      return list.sort((a, b) => a.due_date.localeCompare(b.due_date));
    },
    enabled: Boolean(workspaceId) && campaignsQuery.isSuccess,
  });

  const contents = React.useMemo(() => contentQuery.data?.items ?? [], [contentQuery.data?.items]);
  const creators = React.useMemo(() => creatorsQuery.data?.items ?? [], [creatorsQuery.data?.items]);
  const tasks = React.useMemo(() => tasksQuery.data?.items ?? [], [tasksQuery.data?.items]);
  const allDeliverables = React.useMemo(
    () => deliverablesQuery.data ?? [],
    [deliverablesQuery.data],
  );
  const campaignNameMap = React.useMemo(
    () => new Map(campaigns.map((c) => [c.id, c.name])),
    [campaigns],
  );

  // Operational counts
  const contentInReviewCount = React.useMemo(
    () => contents.filter((c) => c.status === "in_review").length,
    [contents],
  );
  const approvedReadyCount = React.useMemo(
    () => contents.filter((c) => c.status === "approved").length,
    [contents],
  );
  const deliverablesInReviewCount = React.useMemo(
    () => allDeliverables.filter((d) => d.status === "in_review").length,
    [allDeliverables],
  );
  const urgentDeadlinesCount = React.useMemo(() => {
    const delivUrgent = allDeliverables.filter((d) => {
      const info = computeDeadlineInfo(d.due_date, d.status);
      return info && (info.urgency === "overdue" || info.urgency === "due_today" || info.urgency === "upcoming");
    }).length;
    const taskUrgent = tasks.filter((t) => {
      const info = computeDeadlineInfo(t.due_date, t.status);
      return info && (info.urgency === "overdue" || info.urgency === "due_today" || info.urgency === "upcoming");
    }).length;
    return delivUrgent + taskUrgent;
  }, [allDeliverables, tasks]);

  const filteredDeliverables = React.useMemo(() => {
    return allDeliverables.filter((d) => {
      if (delivStatusFilter !== "all" && d.status !== delivStatusFilter) return false;
      if (delivCampaignFilter !== "all" && d.campaign_id !== delivCampaignFilter) return false;
      if (delivCreatorFilter !== "all" && d.creator_id !== delivCreatorFilter) return false;
      if (delivDeadlineFilter !== "all") {
        const info = computeDeadlineInfo(d.due_date, d.status);
        if (delivDeadlineFilter === "overdue" && info?.urgency !== "overdue") return false;
        if (
          delivDeadlineFilter === "upcoming" &&
          info?.urgency !== "upcoming" &&
          info?.urgency !== "due_today"
        ) {
          return false;
        }
      }
      return true;
    });
  }, [
    allDeliverables,
    delivStatusFilter,
    delivCampaignFilter,
    delivCreatorFilter,
    delivDeadlineFilter,
  ]);

  // Deliverable status update mutation
  const updateDeliverableMutation = useMutation({
    mutationFn: async (vars: {
      campaignId: string;
      assignmentId: string;
      nextStatus: DeliverableStatus;
    }) =>
      campaignsApi.updateAssignment(workspaceId, vars.campaignId, vars.assignmentId, {
        status: vars.nextStatus,
      }),
    onSuccess: async (updated) => {
      toast.success(`Deliverable moved to ${humanizeEnum(updated.status)}.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["pipeline-deliverables", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-deliverables", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["studio-creator-deliverables", workspaceId] }),
      ]);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to update deliverable status.");
    },
  });

  // Creator Handoff mutation
  const handoffMutation = useMutation({
    mutationFn: async () => {
      if (!handoffCampaignId || !handoffCreatorId) {
        throw new Error("Select both a campaign and a creator.");
      }
      return campaignsApi.assignCreator(workspaceId, handoffCampaignId, {
        creator_id: handoffCreatorId,
        deliverable_type: handoffDeliverable.trim(),
        fee: Number(handoffFee) || 0,
        due_date: handoffDueDate,
      });
    },
    onSuccess: async (created) => {
      toast.success(`Assigned "${created.deliverable_type}" to ${created.creator_name}.`);
      setHandoffOpen(false);
      setMainTab("deliverables");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["pipeline-deliverables", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["pipeline-campaigns", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-deliverables", workspaceId] }),
      ]);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to assign creator deliverable.");
    },
  });

  const openHandoffModal = (sourceContent?: ContentRead) => {
    const assignableCampaigns = campaigns.filter((c) => c.status !== "completed");
    const defaultCampId =
      sourceContent?.campaign_id &&
      assignableCampaigns.some((c) => c.id === sourceContent.campaign_id)
        ? sourceContent.campaign_id
        : (assignableCampaigns[0]?.id ?? "");
    setHandoffCampaignId(defaultCampId);
    setHandoffCreatorId(creators[0]?.id ?? "");
    setHandoffDeliverable(
      sourceContent
        ? `${inferFormatBadgeLabel(sourceContent.prompt_brief, sourceContent.content_type)} — ${humanizeEnum(sourceContent.platform)} Production`
        : "1x 30s Organic Video Package",
    );
    setHandoffOpen(true);
  };

  const boardColumns: Array<{ status: ContentStatus; title: string; subtitle: string }> = [
    { status: "draft", title: "Drafts", subtitle: "In writing or revision requested" },
    { status: "in_review", title: "In Review", subtitle: "Awaiting editorial decision" },
    { status: "approved", title: "Approved", subtitle: "Ready for creator handoff" },
    { status: "published", title: "Published", subtitle: "Confirmed workspace records" },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Editorial Governance & Creator Operations"
        title="Content Pipeline"
        description="Review scripts and briefs, inspect revision trails, assign approved work to creators, and track deliverable deadlines."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => openHandoffModal()}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Assign Deliverable
            </Button>
            <Button asChild size="sm">
              <Link href="/content">
                <Clapperboard className="h-4 w-4" aria-hidden="true" />
                Open Content Studio
              </Link>
            </Button>
          </div>
        }
      />

      {contentQuery.isError ? (
        <ErrorState
          title="Unable to load content pipeline"
          message={
            contentQuery.error instanceof ApiError
              ? contentQuery.error.message
              : "Failed to load pipeline items."
          }
          onRetry={() => void contentQuery.refetch()}
        />
      ) : null}

      {/* Compact Operational Strip (Strict Entity Distinction) */}
      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="flex items-center justify-between p-4">
            <div>
              <p className="text-[11px] font-semibold tracking-wider text-[#9a4616] uppercase">
                Content In Review
              </p>
              <p className="mt-1 font-editorial text-2xl text-foreground tabular-nums">
                {contentInReviewCount}
              </p>
              <p className="text-xs text-muted-foreground">Scripts &amp; briefs needing sign-off</p>
            </div>
            <FileCheck2 className="h-5 w-5 text-[#9a4616]" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-4">
            <div>
              <p className="text-[11px] font-semibold tracking-wider text-primary uppercase">
                Ready for Handoff
              </p>
              <p className="mt-1 font-editorial text-2xl text-foreground tabular-nums">
                {approvedReadyCount}
              </p>
              <p className="text-xs text-muted-foreground">Approved briefs ready for creators</p>
            </div>
            <UserCheck className="h-5 w-5 text-primary" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-4">
            <div>
              <p className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">
                Deliverables Submitted
              </p>
              <p className="mt-1 font-editorial text-2xl text-foreground tabular-nums">
                {deliverablesInReviewCount}
              </p>
              <p className="text-xs text-muted-foreground">Creator filming items in review</p>
            </div>
            <Users className="h-5 w-5 text-muted-foreground" aria-hidden="true" />
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-4">
            <div>
              <p className="text-[11px] font-semibold tracking-wider text-[#991b1b] uppercase">
                Urgent Deadlines
              </p>
              <p className="mt-1 font-editorial text-2xl text-foreground tabular-nums">
                {urgentDeadlinesCount}
              </p>
              <p className="text-xs text-muted-foreground">Overdue or due within 7 days</p>
            </div>
            <CalendarClock className="h-5 w-5 text-[#991b1b]" aria-hidden="true" />
          </CardContent>
        </Card>
      </section>

      <Tabs
        value={mainTab}
        onValueChange={(v) => setMainTab(v as "editorial" | "deliverables" | "tasks")}
      >
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <TabsList className="w-full justify-start overflow-x-auto sm:w-auto">
            <TabsTrigger value="editorial">
              <GitPullRequest className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Editorial Approvals ({contents.length})
            </TabsTrigger>
            <TabsTrigger value="deliverables">
              <Users className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Creator Deliverables ({allDeliverables.length})
            </TabsTrigger>
            <TabsTrigger value="tasks">
              <CheckSquare className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Team Tasks ({tasks.length})
            </TabsTrigger>
          </TabsList>

          {mainTab === "editorial" ? (
            <div className="flex flex-wrap items-center gap-2">
              <Input
                placeholder="Search briefs..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="h-9 w-full sm:w-44"
              />
              <Select value={campaignFilter} onValueChange={setCampaignFilter}>
                <SelectTrigger className="w-full sm:w-44" aria-label="Filter by campaign">
                  <SelectValue placeholder="All campaigns" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All campaigns</SelectItem>
                  {campaigns.map((camp) => (
                    <SelectItem key={camp.id} value={camp.id}>
                      {camp.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Select value={statusFilter} onValueChange={setStatusFilter}>
                <SelectTrigger className="w-full sm:w-36" aria-label="Filter review status">
                  <SelectValue placeholder="All statuses" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All statuses</SelectItem>
                  <SelectItem value="draft">Draft</SelectItem>
                  <SelectItem value="in_review">In Review</SelectItem>
                  <SelectItem value="approved">Approved</SelectItem>
                  <SelectItem value="published">Published</SelectItem>
                  <SelectItem value="archived">Archived</SelectItem>
                </SelectContent>
              </Select>
              <div className="hidden rounded-md border border-border bg-[#f4f0e8] p-0.5 lg:inline-flex">
                <Button
                  type="button"
                  size="sm"
                  variant={editorialView === "board" ? "default" : "ghost"}
                  className="h-7 px-2.5 text-xs"
                  onClick={() => setEditorialView("board")}
                >
                  Board
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={editorialView === "list" ? "default" : "ghost"}
                  className="h-7 px-2.5 text-xs"
                  onClick={() => setEditorialView("list")}
                >
                  Queue
                </Button>
              </div>
            </div>
          ) : null}
        </div>

        {/* TAB 1: EDITORIAL APPROVAL PIPELINE */}
        <TabsContent value="editorial" className="mt-5">
          {contentQuery.isLoading ? (
            <div className="grid gap-4 lg:grid-cols-4">
              <Skeleton className="h-56 w-full" />
              <Skeleton className="h-56 w-full" />
              <Skeleton className="h-56 w-full" />
              <Skeleton className="h-56 w-full" />
            </div>
          ) : contents.length === 0 ? (
            <EmptyState
              icon={Clapperboard}
              title="No content items match these filters"
              description="Draft scripts or briefs in Content Studio to move them through editorial review."
              action={
                <Button asChild size="sm">
                  <Link href="/content">Open Content Studio</Link>
                </Button>
              }
            />
          ) : (
            <>
              {/* Desktop 4-Lane Board when Board mode active & statusFilter === "all" */}
              {editorialView === "board" && statusFilter === "all" ? (
                <div className="hidden gap-4 lg:grid lg:grid-cols-4">
                  {boardColumns.map((col) => {
                    const colItems = contents.filter((c) => c.status === col.status);
                    return (
                      <div
                        key={col.status}
                        className="flex min-w-0 flex-col rounded-lg border border-border bg-[#f6f3ec]/70"
                      >
                        <div className="flex items-center justify-between border-b border-border px-3.5 py-3">
                          <div>
                            <p className="text-xs font-semibold text-foreground">{col.title}</p>
                            <p className="text-[11px] text-muted-foreground">{col.subtitle}</p>
                          </div>
                          <Badge variant="neutral" className="font-mono text-[11px]">
                            {colItems.length}
                          </Badge>
                        </div>

                        <div className="flex-1 space-y-2.5 p-3">
                          {colItems.length === 0 ? (
                            <p className="py-6 text-center text-xs text-muted-foreground">
                              No items in {col.title.toLowerCase()}
                            </p>
                          ) : (
                            colItems.map((item) => {
                              const campName = item.campaign_id
                                ? campaignNameMap.get(item.campaign_id)
                                : null;
                              return (
                                <button
                                  key={item.id}
                                  type="button"
                                  onClick={() => setReviewItem(item)}
                                  className="w-full space-y-2 rounded-md border border-border bg-card p-3 text-left shadow-2xs transition-colors hover:border-primary/50 cursor-pointer"
                                >
                                  <div className="flex items-start justify-between gap-1.5">
                                    <span className="text-xs font-semibold text-foreground">
                                      {inferFormatBadgeLabel(item.prompt_brief, item.content_type)}
                                    </span>
                                    <DataOriginBadge origin={item.data_origin} />
                                  </div>
                                  {campName ? (
                                    <p className="truncate text-[11px] font-medium text-primary">
                                      {campName}
                                    </p>
                                  ) : null}
                                  <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                                    {item.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "")}
                                  </p>
                                  {item.review_notes ? (
                                    <p className="line-clamp-1 rounded bg-[#fdf5ed] px-2 py-1 text-[10px] text-[#7c3912]">
                                      Note: {item.review_notes}
                                    </p>
                                  ) : null}
                                  <div className="flex items-center justify-between pt-1 text-[10px] text-muted-foreground">
                                    <span>{humanizeEnum(item.platform)}</span>
                                    <span className="tabular-nums">{formatDate(item.updated_at)}</span>
                                  </div>
                                </button>
                              );
                            })
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : null}

              {/* Responsive Queue List (Always shown on < lg, or on lg when Queue mode / status filter is active) */}
              <div
                className={
                  editorialView === "board" && statusFilter === "all"
                    ? "space-y-3 lg:hidden"
                    : "space-y-3"
                }
              >
                {contents.map((item) => {
                  const campName = item.campaign_id ? campaignNameMap.get(item.campaign_id) : null;
                  return (
                    <Card key={item.id} className="min-w-0">
                      <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-center sm:justify-between">
                        <div className="min-w-0 space-y-1.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="text-sm font-semibold text-foreground">
                              {inferFormatBadgeLabel(item.prompt_brief, item.content_type)}
                            </span>
                            <Badge variant="neutral" className="text-[11px]">
                              {humanizeEnum(item.platform)}
                            </Badge>
                            <StatusBadge status={item.status} />
                            <DataOriginBadge origin={item.data_origin} />
                          </div>
                          {campName ? (
                            <p className="text-xs font-medium text-primary">{campName}</p>
                          ) : null}
                          <p className="line-clamp-2 text-xs text-muted-foreground">
                            {item.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "")}
                          </p>
                          <p className="text-[11px] text-muted-foreground">
                            Owner:{" "}
                            {formatActorReference(
                              item.created_by_user_id,
                              currentUserId,
                              currentUserName,
                            )}{" "}
                            · Updated {formatDateTime(item.updated_at)}
                          </p>
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-2">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => setReviewItem(item)}
                          >
                            Review &amp; Revisions
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                          {item.status === "approved" ? (
                            <Button
                              type="button"
                              size="sm"
                              onClick={() => openHandoffModal(item)}
                            >
                              <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                              Hand Off
                            </Button>
                          ) : null}
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            </>
          )}
        </TabsContent>

        {/* TAB 2: CREATOR DELIVERABLES & HANDOFF TRACKER */}
        <TabsContent value="deliverables" className="mt-5 space-y-4">
          <div className="rounded-lg border border-border bg-[#faf8f4] px-3.5 py-2.5 text-xs text-muted-foreground">
            Creator deliverables track production handoffs separately from editorial content. Completing a deliverable records internal production sign-off only and does not publish to external social platforms.
          </div>

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <Select value={delivStatusFilter} onValueChange={setDelivStatusFilter}>
              <SelectTrigger aria-label="Filter deliverable stage">
                <SelectValue placeholder="All deliverable stages" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All deliverable stages</SelectItem>
                <SelectItem value="assigned">Assigned</SelectItem>
                <SelectItem value="briefed">Briefed / In production</SelectItem>
                <SelectItem value="in_review">Submitted (In Review)</SelectItem>
                <SelectItem value="published">Completed (Production)</SelectItem>
              </SelectContent>
            </Select>

            <Select value={delivDeadlineFilter} onValueChange={setDelivDeadlineFilter}>
              <SelectTrigger aria-label="Filter deliverable deadlines">
                <SelectValue placeholder="All deadlines" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All deadlines</SelectItem>
                <SelectItem value="overdue">Overdue</SelectItem>
                <SelectItem value="upcoming">Due today or within 7 days</SelectItem>
              </SelectContent>
            </Select>

            <Select value={delivCampaignFilter} onValueChange={setDelivCampaignFilter}>
              <SelectTrigger aria-label="Filter deliverables by campaign">
                <SelectValue placeholder="All campaigns" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All campaigns</SelectItem>
                {campaigns.map((camp) => (
                  <SelectItem key={camp.id} value={camp.id}>
                    {camp.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select value={delivCreatorFilter} onValueChange={setDelivCreatorFilter}>
              <SelectTrigger aria-label="Filter deliverables by creator">
                <SelectValue placeholder="All creators" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All creators</SelectItem>
                {creators.map((c) => (
                  <SelectItem key={c.id} value={c.id}>
                    {c.name} ({c.handle})
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {deliverablesQuery.isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-24 w-full" />
              <Skeleton className="h-24 w-full" />
            </div>
          ) : filteredDeliverables.length === 0 ? (
            <EmptyState
              icon={Users}
              title="No creator deliverables match these filters"
              description="Assign an approved creative brief to a creator to track filming progress and due dates."
              action={
                <Button type="button" size="sm" onClick={() => openHandoffModal()}>
                  Assign Creator Deliverable
                </Button>
              }
            />
          ) : (
            <div className="space-y-3">
              {filteredDeliverables.map((deliv) => {
                const transitions = DELIVERABLE_TRANSITIONS[deliv.status] ?? [];
                return (
                  <Card key={deliv.id} className="min-w-0">
                    <CardContent className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between">
                      <div className="min-w-0 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-sm font-semibold text-foreground">
                            {deliv.deliverable_type}
                          </span>
                          <StatusBadge
                            status={deliv.status}
                            label={deliv.status === "published" ? "Production Complete" : undefined}
                          />
                          <DeadlinePill dueDate={deliv.due_date} status={deliv.status} />
                          <DataOriginBadge origin={deliv.campaignOrigin} />
                        </div>
                        <p className="text-xs text-muted-foreground">
                          <strong className="text-foreground">{deliv.creator_name}</strong> (
                          {deliv.creator_handle}) · {humanizeEnum(deliv.creator_platform)} ·{" "}
                          {deliv.campaignName}
                        </p>
                        <p className="text-[11px] text-muted-foreground tabular-nums">
                          Stage: {describeDeliverableStage(deliv.status)} · Fee{" "}
                          {formatCurrency(deliv.fee)} · Due {formatDate(deliv.due_date)}
                        </p>
                      </div>

                      {transitions.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-2">
                          {transitions.map((opt) => (
                            <Button
                              key={opt.nextStatus}
                              type="button"
                              size="sm"
                              variant={opt.tone === "primary" ? "default" : "outline"}
                              disabled={updateDeliverableMutation.isPending}
                              onClick={() =>
                                updateDeliverableMutation.mutate({
                                  campaignId: deliv.campaign_id,
                                  assignmentId: deliv.id,
                                  nextStatus: opt.nextStatus,
                                })
                              }
                            >
                              {opt.nextStatus === "published" ? (
                                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              ) : opt.nextStatus === "in_review" ? (
                                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                              ) : null}
                              {opt.label}
                            </Button>
                          ))}
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </TabsContent>

        {/* TAB 3: TEAM PRODUCTION TASKS */}
        <TabsContent value="tasks" className="mt-5">
          {tasksQuery.isLoading ? (
            <Skeleton className="h-32 w-full" />
          ) : tasks.length === 0 ? (
            <EmptyState
              icon={CheckSquare}
              title="No production tasks recorded"
              description="Coordinator tasks created directly or via confirmed assistant actions appear here separately from scripts and creator deliverables."
            />
          ) : (
            <div className="space-y-3">
              {tasks.map((task) => {
                const campName = task.campaign_id ? campaignNameMap.get(task.campaign_id) : null;
                return (
                  <Card key={task.id}>
                    <CardHeader className="py-3.5">
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <CardTitle className="text-sm">{task.title}</CardTitle>
                            <Badge variant="outline">{humanizeEnum(task.priority)}</Badge>
                            <StatusBadge status={task.status} />
                            <DeadlinePill dueDate={task.due_date} status={task.status} />
                          </div>
                          <CardDescription>{task.description}</CardDescription>
                          <p className="text-[11px] text-muted-foreground">
                            {campName ? `${campName} · ` : ""}
                            Assignee:{" "}
                            {formatActorReference(
                              task.assigned_to_user_id ?? task.created_by_user_id,
                              currentUserId,
                              currentUserName,
                            )}
                          </p>
                        </div>
                        <Badge variant="neutral" className="self-start sm:self-center">
                          {humanizeEnum(task.platform)}
                        </Badge>
                      </div>
                    </CardHeader>
                  </Card>
                );
              })}
            </div>
          )}
        </TabsContent>
      </Tabs>

      {/* Detailed Editorial Review & Revisions Modal */}
      <EditorialReviewDialog
        workspaceId={workspaceId}
        currentUserId={currentUserId}
        currentUserName={currentUserName}
        isWorkspaceAdmin={isWorkspaceAdmin}
        item={reviewItem}
        campaigns={campaigns}
        onClose={() => setReviewItem(null)}
        onUpdated={(updated) => setReviewItem(updated)}
        onRequestHandoff={(item) => {
          setReviewItem(null);
          openHandoffModal(item);
        }}
      />

      {/* Creator Handoff / Assign Deliverable Modal */}
      <Dialog open={handoffOpen} onOpenChange={setHandoffOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle className="font-editorial text-xl font-normal">
              Assign Creator Deliverable
            </DialogTitle>
            <DialogDescription>
              Create a tracked creator deliverable under an active or planned workspace campaign.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-3.5 text-sm">
            <div className="space-y-1.5">
              <Label htmlFor="handoff-campaign">Campaign</Label>
              <Select value={handoffCampaignId} onValueChange={setHandoffCampaignId}>
                <SelectTrigger id="handoff-campaign">
                  <SelectValue placeholder="Choose campaign" />
                </SelectTrigger>
                <SelectContent>
                  {campaigns
                    .filter((c) => c.status !== "completed")
                    .map((camp) => (
                      <SelectItem key={camp.id} value={camp.id}>
                        {camp.name} ({humanizeEnum(camp.status)})
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="handoff-creator">Creator</Label>
              <Select value={handoffCreatorId} onValueChange={setHandoffCreatorId}>
                <SelectTrigger id="handoff-creator">
                  <SelectValue placeholder="Choose creator" />
                </SelectTrigger>
                <SelectContent>
                  {creators.map((c) => (
                    <SelectItem key={c.id} value={c.id}>
                      {c.name} ({c.handle} · {humanizeEnum(c.platform)})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="handoff-deliverable">Deliverable Specification</Label>
              <Input
                id="handoff-deliverable"
                value={handoffDeliverable}
                onChange={(e) => setHandoffDeliverable(e.target.value)}
                placeholder="e.g., 2x 30s TikTok Organic Reels"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="handoff-fee">Creator Fee (USD)</Label>
                <Input
                  id="handoff-fee"
                  type="number"
                  min={0}
                  step="50"
                  value={handoffFee}
                  onChange={(e) => setHandoffFee(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="handoff-due">Due Date</Label>
                <Input
                  id="handoff-due"
                  type="date"
                  value={handoffDueDate}
                  onChange={(e) => setHandoffDueDate(e.target.value)}
                />
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setHandoffOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              disabled={
                !handoffCampaignId ||
                !handoffCreatorId ||
                handoffDeliverable.trim().length < 2 ||
                !handoffDueDate
              }
              isLoading={handoffMutation.isPending}
              onClick={() => handoffMutation.mutate()}
            >
              <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Confirm Assignment
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
