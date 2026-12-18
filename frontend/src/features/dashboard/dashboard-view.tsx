"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpen,
  CalendarClock,
  CheckSquare,
  Clapperboard,
  FileText,
  Megaphone,
  RefreshCw,
  Sparkles,
  Users,
} from "lucide-react";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { IntegrationPill } from "@/components/common/integration-pill";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { PerformanceChart } from "@/components/dashboard/performance-chart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  ApiError,
  assetsApi,
  campaignsApi,
  contentApi,
  dashboardApi,
  knowledgeApi,
  systemApi,
} from "@/lib/api/client";
import {
  formatCompactNumber,
  formatCurrency,
  formatDate,
  formatPercent,
  humanizeEnum,
} from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type { CampaignCreatorRead, DataOrigin } from "@/types/api";

type OriginFilter = "all" | DataOrigin;
type QueueTab = "priority" | "content" | "deliverables" | "tasks";

interface DeliverableWithCampaign extends CampaignCreatorRead {
  campaignName: string;
  campaignOrigin: DataOrigin;
}

export function DashboardView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const [originFilter, setOriginFilter] = React.useState<OriginFilter>("all");
  const [queueTab, setQueueTab] = React.useState<QueueTab>("priority");
  const dataOriginParam = originFilter === "all" ? undefined : originFilter;

  const summaryQuery = useQuery({
    queryKey: ["dashboard-summary", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      dashboardApi.getSummary(workspaceId, { data_origin: dataOriginParam, days: 30 }, signal),
    enabled: Boolean(workspaceId),
  });

  const campaignAnalyticsQuery = useQuery({
    queryKey: ["dashboard-campaigns", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      dashboardApi.getCampaignAnalytics(
        workspaceId,
        { data_origin: dataOriginParam, page: 1, page_size: 6 },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const campaignIdsKey = React.useMemo(
    () => (campaignAnalyticsQuery.data?.campaigns.items ?? []).map((c) => c.campaign_id).join(","),
    [campaignAnalyticsQuery.data?.campaigns.items],
  );

  const deliverablesQuery = useQuery({
    queryKey: ["dashboard-deliverables", workspaceId, originFilter, campaignIdsKey],
    queryFn: async ({ signal }) => {
      const items = campaignAnalyticsQuery.data?.campaigns.items ?? [];
      if (items.length === 0) return [] as DeliverableWithCampaign[];
      const details = await Promise.all(
        items.map((c) => campaignsApi.getDetail(workspaceId, c.campaign_id, signal)),
      );
      const flattened: DeliverableWithCampaign[] = [];
      for (const camp of details) {
        for (const assignment of camp.creator_assignments) {
          flattened.push({
            ...assignment,
            campaignName: camp.name,
            campaignOrigin: camp.data_origin,
          });
        }
      }
      return flattened.sort((a, b) => a.due_date.localeCompare(b.due_date));
    },
    enabled: Boolean(workspaceId) && campaignAnalyticsQuery.isSuccess,
  });

  const contentAnalyticsQuery = useQuery({
    queryKey: ["dashboard-content", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      dashboardApi.getContentAnalytics(workspaceId, { data_origin: dataOriginParam }, signal),
    enabled: Boolean(workspaceId),
  });

  const creatorAnalyticsQuery = useQuery({
    queryKey: ["dashboard-creators", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      dashboardApi.getCreatorAnalytics(workspaceId, { data_origin: dataOriginParam }, signal),
    enabled: Boolean(workspaceId),
  });

  const knowledgeDocsQuery = useQuery({
    queryKey: ["dashboard-knowledge-docs", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      knowledgeApi.listDocuments(
        workspaceId,
        { data_origin: dataOriginParam, page: 1, page_size: 20 },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const videoAssetsQuery = useQuery({
    queryKey: ["dashboard-video-assets", workspaceId, originFilter],
    queryFn: ({ signal }) =>
      assetsApi.list(
        workspaceId,
        { asset_kind: "video", data_origin: dataOriginParam, page: 1, page_size: 20 },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const contentListQuery = useQuery({
    queryKey: ["dashboard-content-queue", workspaceId],
    queryFn: ({ signal }) => contentApi.list(workspaceId, { page: 1, page_size: 20 }, signal),
    enabled: Boolean(workspaceId),
  });

  const tasksListQuery = useQuery({
    queryKey: ["dashboard-tasks-queue", workspaceId],
    queryFn: ({ signal }) => contentApi.listTasks(workspaceId, { page: 1, page_size: 20 }, signal),
    enabled: Boolean(workspaceId),
  });

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const handleRefreshAll = () => {
    void summaryQuery.refetch();
    void campaignAnalyticsQuery.refetch();
    void deliverablesQuery.refetch();
    void contentAnalyticsQuery.refetch();
    void creatorAnalyticsQuery.refetch();
    void knowledgeDocsQuery.refetch();
    void videoAssetsQuery.refetch();
    void contentListQuery.refetch();
    void tasksListQuery.refetch();
    void capabilitiesQuery.refetch();
  };

  const summary = summaryQuery.data;
  const contentStats = contentAnalyticsQuery.data;
  const creatorStats = creatorAnalyticsQuery.data;
  const campaigns = campaignAnalyticsQuery.data?.campaigns.items ?? [];
  const allDeliverables = React.useMemo(
    () => deliverablesQuery.data ?? [],
    [deliverablesQuery.data],
  );
  const totalKnowledgeDocs = knowledgeDocsQuery.data?.total ?? 0;
  const indexedKnowledgeDocs = summary?.indexed_knowledge_documents ?? 0;
  const videoAssetsCount = videoAssetsQuery.data?.total ?? 0;

  const pendingDeliverables = React.useMemo(
    () => allDeliverables.filter((d) => d.status !== "published"),
    [allDeliverables],
  );
  const deliverablesInReviewCount = React.useMemo(
    () => allDeliverables.filter((d) => d.status === "in_review").length,
    [allDeliverables],
  );
  const deliverablesInProductionCount = React.useMemo(
    () => allDeliverables.filter((d) => d.status === "assigned" || d.status === "briefed").length,
    [allDeliverables],
  );

  const filteredContents = React.useMemo(() => {
    const items = contentListQuery.data?.items ?? [];
    const byOrigin =
      originFilter === "all" ? items : items.filter((item) => item.data_origin === originFilter);
    return [...byOrigin].sort((a, b) => {
      const rank = (status: string) =>
        status === "in_review" ? 0 : status === "draft" ? 1 : status === "approved" ? 2 : 3;
      return rank(a.status) - rank(b.status);
    });
  }, [contentListQuery.data?.items, originFilter]);

  const actionableContents = React.useMemo(
    () => filteredContents.filter((c) => c.status === "in_review" || c.status === "draft"),
    [filteredContents],
  );

  const filteredTasks = React.useMemo(() => {
    const items = tasksListQuery.data?.items ?? [];
    return originFilter === "all"
      ? items
      : items.filter((item) => item.data_origin === originFilter);
  }, [tasksListQuery.data?.items, originFilter]);

  const activeTasksCount = React.useMemo(
    () =>
      filteredTasks.filter(
        (t) => t.status === "todo" || t.status === "in_progress" || t.status === "in_review",
      ).length,
    [filteredTasks],
  );

  const publishingConnectedCount = React.useMemo(() => {
    if (!capabilitiesQuery.data) return 0;
    return Object.values(capabilitiesQuery.data.external_publishing).filter((c) => c.connected)
      .length;
  }, [capabilitiesQuery.data]);

  const knowledgeStatusLine = React.useMemo(() => {
    if (!contentStats) return null;
    const cited = contentStats.rag_grounded_count;
    const total = contentStats.total_contents;
    if (indexedKnowledgeDocs > 0) {
      return `${cited} of ${total} content items cite Knowledge Hub (${indexedKnowledgeDocs} of ${totalKnowledgeDocs} docs indexed)`;
    }
    if (totalKnowledgeDocs > 0) {
      return `${cited} of ${total} content items reference Knowledge Hub docs (${totalKnowledgeDocs} pending vector indexing)`;
    }
    return `${cited} of ${total} content items store doc references (0 Knowledge Hub docs)`;
  }, [contentStats, indexedKnowledgeDocs, totalKnowledgeDocs]);

  const inReviewContentCount =
    contentStats?.status_counts.in_review ?? summary?.pending_content_approvals ?? 0;

  return (
    <div className="space-y-6 lg:space-y-7">
      <PageHeader
        eyebrow="GrowthDesk — Organic Growth, From Idea to Impact"
        title="Studio Overview"
        description={
          activeWorkspace
            ? `Creative production, deliverables in review, and growth results for ${activeWorkspace.name}.`
            : "Creative production, deliverables in review, and workspace growth results."
        }
        actions={
          <div className="flex w-full flex-wrap items-center gap-2 lg:w-auto">
            <div
              role="group"
              aria-label="Filter data origin"
              className="grid flex-1 grid-cols-3 rounded-md border border-border bg-card p-0.5 sm:inline-flex sm:flex-none"
            >
              {(
                [
                  { id: "all", label: "All Records" },
                  { id: "user_created", label: "Team Created" },
                  { id: "demo_seed", label: "Demo Seed" },
                ] as const
              ).map((tab) => (
                <Button
                  key={tab.id}
                  type="button"
                  size="sm"
                  variant={originFilter === tab.id ? "default" : "ghost"}
                  onClick={() => setOriginFilter(tab.id)}
                  className="h-8 px-2.5 text-xs sm:h-7"
                >
                  {tab.label}
                </Button>
              ))}
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-9 sm:h-8"
              onClick={handleRefreshAll}
              disabled={summaryQuery.isFetching}
            >
              <RefreshCw
                className={summaryQuery.isFetching ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"}
                aria-hidden="true"
              />
              Refresh
            </Button>
          </div>
        }
      />

      {summaryQuery.isError ? (
        <ErrorState
          title="Unable to load studio overview"
          message={
            summaryQuery.error instanceof ApiError
              ? summaryQuery.error.message
              : "Failed to load workspace summary."
          }
          setupHint={summaryQuery.error instanceof ApiError ? summaryQuery.error.setupHint : null}
          onRetry={() => void summaryQuery.refetch()}
        />
      ) : null}

      {/* Band 1: Creative Production Prominent Strip (Desktop 8:4, Tablet stacked cleanly, Mobile crisp) */}
      <section aria-label="Creative studio summary" className="grid gap-5 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-8">
          <CardHeader className="flex flex-row items-center justify-between gap-3 border-b border-border/70 py-3.5">
            <div className="min-w-0">
              <CardTitle className="font-editorial text-lg font-normal">
                Creative Production &amp; Editorial Pipeline
              </CardTitle>
              <CardDescription>
                Content drafts, creator deliverables, and creative tasks tracked separately.
              </CardDescription>
            </div>
            <Link
              href="/content"
              className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary hover:underline"
            >
              Open studio
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </CardHeader>
          <CardContent className="pt-5">
            {summaryQuery.isLoading || contentAnalyticsQuery.isLoading ? (
              <div className="grid gap-4 sm:grid-cols-3">
                <Skeleton className="h-20 w-full" />
                <Skeleton className="h-20 w-full" />
                <Skeleton className="h-20 w-full" />
              </div>
            ) : (
              <div className="space-y-5">
                <div className="grid gap-4 sm:grid-cols-3 sm:gap-0 sm:divide-x sm:divide-border">
                  <div className="space-y-1 border-b border-border/70 pb-3.5 sm:border-b-0 sm:pr-4 sm:pb-0">
                    <p className="text-xs font-semibold tracking-wide text-[#9a4616] uppercase">
                      Awaiting Review
                    </p>
                    <p className="font-editorial text-3xl font-normal text-foreground tabular-nums">
                      {inReviewContentCount + deliverablesInReviewCount}
                    </p>
                    <p className="text-xs leading-relaxed text-muted-foreground tabular-nums">
                      {inReviewContentCount} content drafts · {deliverablesInReviewCount} creator{" "}
                      {deliverablesInReviewCount === 1 ? "deliverable" : "deliverables"}
                    </p>
                  </div>

                  <div className="space-y-1 border-b border-border/70 pb-3.5 sm:border-b-0 sm:px-4 sm:pb-0">
                    <p className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                      Deliverables &amp; Drafting
                    </p>
                    <p className="font-editorial text-3xl font-normal text-foreground tabular-nums">
                      {pendingDeliverables.length}
                    </p>
                    <p className="text-xs leading-relaxed text-muted-foreground tabular-nums">
                      {deliverablesInProductionCount} briefed/assigned ·{" "}
                      {contentStats?.status_counts.draft ?? 0} draft copy · {videoAssetsCount} video
                      files
                    </p>
                  </div>

                  <div className="space-y-1 sm:pl-4">
                    <p className="text-xs font-semibold tracking-wide text-primary uppercase">
                      Approved &amp; Published
                    </p>
                    <p className="font-editorial text-3xl font-normal text-foreground tabular-nums">
                      {(contentStats?.status_counts.approved ?? 0) +
                        (contentStats?.status_counts.published ?? 0)}
                    </p>
                    <p className="text-xs leading-relaxed text-muted-foreground tabular-nums">
                      {contentStats?.status_counts.approved ?? 0} approved ·{" "}
                      {contentStats?.status_counts.published ?? 0} published · {activeTasksCount} open
                      tasks
                    </p>
                  </div>
                </div>

                {contentStats ? (
                  <div className="space-y-2 border-t border-border pt-4">
                    <div className="flex flex-col gap-1.5 text-xs text-muted-foreground sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                        <span>Draft: {contentStats.status_counts.draft}</span>
                        <span>In Review: {contentStats.status_counts.in_review}</span>
                        <span>Approved: {contentStats.status_counts.approved}</span>
                        <span>Published: {contentStats.status_counts.published}</span>
                        <span>Archived: {contentStats.status_counts.archived}</span>
                      </div>
                      {knowledgeStatusLine ? (
                        <span className="font-medium text-foreground">{knowledgeStatusLine}</span>
                      ) : null}
                    </div>
                    {publishingConnectedCount === 0 ? (
                      <p className="text-[11px] leading-relaxed text-muted-foreground">
                        External social publishing is not connected; published counts reflect recorded
                        workspace entries only.
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right 4 cols on Desktop, structured 3-column horizontal strip on Tablet */}
        <div className="flex min-w-0 flex-col justify-between rounded-lg border border-[#dfd8c8] bg-[#f2ede3] p-5 lg:col-span-4">
          {summaryQuery.isLoading ? (
            <div className="space-y-3">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-8 w-28" />
              <Skeleton className="h-4 w-44" />
            </div>
          ) : summary ? (
            <>
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <span className="text-[11px] font-semibold tracking-[0.12em] text-[#5c544b] uppercase">
                    Creator Community &amp; Impact
                  </span>
                  <Link href="/creators" className="text-xs font-medium text-primary hover:underline">
                    Directory
                  </Link>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <p className="font-editorial text-2xl font-normal text-foreground tabular-nums">
                      {summary.total_creators}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Creators · {formatPercent(summary.average_engagement_rate)} avg eng.
                    </p>
                  </div>
                  <div>
                    <p className="font-editorial text-2xl font-normal text-foreground tabular-nums">
                      {formatCompactNumber(summary.total_campaign_impressions)}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Tracked impressions ({summary.active_campaigns} active)
                    </p>
                  </div>
                </div>
              </div>

              <div className="mt-4 space-y-1.5 border-t border-[#ddd5c5] pt-3.5 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Attributed Revenue</span>
                  <span className="font-semibold text-foreground tabular-nums">
                    {formatCurrency(summary.total_campaign_revenue)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Campaign Spend &amp; ROAS</span>
                  <span className="text-foreground tabular-nums">
                    {formatCurrency(summary.total_campaign_spend)} · {summary.blended_roas.toFixed(2)}x
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Knowledge Hub Docs</span>
                  <span className="text-foreground tabular-nums">
                    {indexedKnowledgeDocs} of {totalKnowledgeDocs} indexed
                  </span>
                </div>
              </div>
            </>
          ) : null}
        </div>
      </section>

      {/* Band 2: Actionable Deliverables & Editorial Review Queue + Trend */}
      <section className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-7">
          <CardHeader className="flex flex-col gap-3 border-b border-border/70">
            <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle className="font-editorial text-lg font-normal">
                  Actionable Deliverables &amp; Editorial Queue
                </CardTitle>
                <CardDescription>
                  Pending creator deliverables, editorial drafts, and production tasks shown by
                  type.
                </CardDescription>
              </div>
              <Link
                href="/campaigns"
                className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary hover:underline"
              >
                Manage campaigns
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
            <div className="flex flex-wrap gap-1 rounded-md border border-border bg-[#f4f0e8] p-0.5 self-start">
              {(
                [
                  {
                    id: "priority",
                    label: `Priority (${pendingDeliverables.length + actionableContents.length})`,
                    icon: CalendarClock,
                  },
                  {
                    id: "deliverables",
                    label: `Deliverables (${allDeliverables.length})`,
                    icon: Users,
                  },
                  {
                    id: "content",
                    label: `Content (${filteredContents.length})`,
                    icon: FileText,
                  },
                  {
                    id: "tasks",
                    label: `Tasks (${filteredTasks.length})`,
                    icon: CheckSquare,
                  },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                return (
                  <Button
                    key={tab.id}
                    type="button"
                    size="sm"
                    variant={queueTab === tab.id ? "default" : "ghost"}
                    onClick={() => setQueueTab(tab.id)}
                    className="h-8 px-2.5 text-xs sm:h-7"
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    {tab.label}
                  </Button>
                );
              })}
            </div>
          </CardHeader>
          <CardContent className="pt-4">
            {queueTab === "priority" ? (
              deliverablesQuery.isLoading || contentListQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </div>
              ) : pendingDeliverables.length === 0 && actionableContents.length === 0 ? (
                <EmptyState
                  icon={Clapperboard}
                  title="Nothing awaiting action right now"
                  description="All creator deliverables are published and no content drafts are pending review."
                  action={
                    <Button asChild size="sm">
                      <Link href="/content">Open Content Studio</Link>
                    </Button>
                  }
                />
              ) : (
                <div className="space-y-5">
                  {pendingDeliverables.length > 0 ? (
                    <div className="space-y-2">
                      <p className="text-[11px] font-semibold tracking-[0.1em] text-muted-foreground uppercase">
                        Pending Creator Deliverables
                      </p>
                      <div className="divide-y divide-border rounded-md border border-border/80 bg-[#fcfaf6] px-3.5">
                        {pendingDeliverables.slice(0, 4).map((deliv) => (
                          <div
                            key={deliv.id}
                            className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div className="min-w-0 space-y-1">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="text-sm font-medium text-foreground">
                                  {deliv.deliverable_type}
                                </span>
                                <Badge variant="outline" className="text-[11px]">
                                  {humanizeEnum(deliv.creator_platform)}
                                </Badge>
                                <DataOriginBadge origin={deliv.campaignOrigin} />
                              </div>
                              <p className="text-xs text-muted-foreground">
                                {deliv.creator_name} ({deliv.creator_handle}) · {deliv.campaignName}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center justify-between gap-2 sm:flex-col sm:items-end">
                              <StatusBadge status={deliv.status} />
                              <span className="text-[11px] text-muted-foreground tabular-nums">
                                Due {formatDate(deliv.due_date)}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {actionableContents.length > 0 ? (
                    <div className="space-y-2">
                      <p className="text-[11px] font-semibold tracking-[0.1em] text-muted-foreground uppercase">
                        Content Awaiting Review &amp; Drafts
                      </p>
                      <div className="divide-y divide-border rounded-md border border-border/80 px-3.5">
                        {actionableContents.slice(0, 4).map((item) => (
                          <div
                            key={item.id}
                            className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:justify-between"
                          >
                            <div className="min-w-0 space-y-1">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="text-sm font-medium text-foreground">
                                  {humanizeEnum(item.content_type)}
                                </span>
                                <Badge variant="neutral" className="text-[11px]">
                                  {humanizeEnum(item.platform)}
                                </Badge>
                                {item.used_rag_doc_ids.length > 0 ? (
                                  <Badge variant="default" className="text-[11px]">
                                    <Sparkles className="h-3 w-3" aria-hidden="true" />
                                    Doc cited
                                  </Badge>
                                ) : null}
                                <DataOriginBadge origin={item.data_origin} />
                              </div>
                              <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                                {item.prompt_brief}
                              </p>
                            </div>
                            <div className="flex shrink-0 items-center justify-between gap-2 sm:flex-col sm:items-end">
                              <StatusBadge status={item.status} />
                              <span className="text-[11px] text-muted-foreground tabular-nums">
                                {formatDate(item.updated_at)}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : null}
                </div>
              )
            ) : queueTab === "deliverables" ? (
              deliverablesQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </div>
              ) : allDeliverables.length === 0 ? (
                <EmptyState
                  icon={Users}
                  title="No creator deliverables recorded"
                  description="Assign creators to active campaigns to track organic video and post deliverables."
                />
              ) : (
                <div className="divide-y divide-border">
                  {allDeliverables.map((deliv) => (
                    <div
                      key={deliv.id}
                      className="flex flex-col gap-2 py-3.5 first:pt-1 last:pb-1 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-sm font-medium text-foreground">
                            {deliv.deliverable_type}
                          </span>
                          <Badge variant="outline" className="text-[11px]">
                            {humanizeEnum(deliv.creator_platform)}
                          </Badge>
                          <DataOriginBadge origin={deliv.campaignOrigin} />
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {deliv.creator_name} ({deliv.creator_handle}) · {deliv.campaignName}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center justify-between gap-2 sm:flex-col sm:items-end">
                        <StatusBadge status={deliv.status} />
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          Due {formatDate(deliv.due_date)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )
            ) : queueTab === "content" ? (
              contentListQuery.isLoading ? (
                <div className="space-y-3">
                  <Skeleton className="h-16 w-full" />
                  <Skeleton className="h-16 w-full" />
                </div>
              ) : filteredContents.length === 0 ? (
                <EmptyState
                  icon={Clapperboard}
                  title="No content drafts in this view"
                  description="Open Content Studio to draft video scripts, hooks, or creator briefs."
                  action={
                    <Button asChild size="sm">
                      <Link href="/content">Open Content Studio</Link>
                    </Button>
                  }
                />
              ) : (
                <div className="divide-y divide-border">
                  {filteredContents.slice(0, 6).map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-col gap-2 py-3.5 first:pt-1 last:pb-1 sm:flex-row sm:items-start sm:justify-between"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-sm font-medium text-foreground">
                            {humanizeEnum(item.content_type)}
                          </span>
                          <Badge variant="neutral" className="text-[11px]">
                            {humanizeEnum(item.platform)}
                          </Badge>
                          {item.used_rag_doc_ids.length > 0 ? (
                            <Badge variant="default" className="text-[11px]">
                              <Sparkles className="h-3 w-3" aria-hidden="true" />
                              Doc cited
                            </Badge>
                          ) : null}
                          <DataOriginBadge origin={item.data_origin} />
                        </div>
                        <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                          {item.prompt_brief}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center justify-between gap-2 sm:flex-col sm:items-end">
                        <StatusBadge status={item.status} />
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          {formatDate(item.updated_at)}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )
            ) : tasksListQuery.isLoading ? (
              <div className="space-y-3">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : filteredTasks.length === 0 ? (
              <EmptyState
                icon={CheckSquare}
                title="No creative production tasks yet"
                description="Tasks coordinate production milestones separately from generated drafts and creator deliverables."
              />
            ) : (
              <div className="divide-y divide-border">
                {filteredTasks.slice(0, 6).map((task) => (
                  <div
                    key={task.id}
                    className="flex flex-col gap-2 py-3.5 first:pt-1 last:pb-1 sm:flex-row sm:items-start sm:justify-between"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-sm font-medium text-foreground">{task.title}</span>
                        <Badge variant="outline" className="text-[11px]">
                          {humanizeEnum(task.priority)}
                        </Badge>
                        <DataOriginBadge origin={task.data_origin} />
                      </div>
                      <p className="line-clamp-1 text-xs text-muted-foreground">
                        {task.description}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center justify-between gap-2 sm:flex-col sm:items-end">
                      <StatusBadge status={task.status} />
                      {task.due_date ? (
                        <span className="text-[11px] text-muted-foreground tabular-nums">
                          Due {formatDate(task.due_date)}
                        </span>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        <div className="min-w-0 lg:col-span-5">
          {summaryQuery.isLoading ? (
            <Card className="h-full">
              <CardHeader>
                <Skeleton className="h-4 w-48" />
                <Skeleton className="h-3 w-72" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-64 w-full" />
              </CardContent>
            </Card>
          ) : (
            <PerformanceChart
              points={summary?.daily_performance ?? []}
              reachTrackingAvailable={summary?.reach_tracking_available ?? false}
            />
          )}
        </div>
      </section>

      {/* Band 3: Campaigns (Mobile scannable cards + Desktop/Tablet table) & Creator/Service Summary */}
      <section className="grid gap-6 lg:grid-cols-12">
        <Card className="min-w-0 lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between gap-3 border-b border-border/70">
            <div className="min-w-0">
              <CardTitle className="font-editorial text-lg font-normal">
                Campaigns &amp; Tracked Results
              </CardTitle>
              <CardDescription>
                Active and recent initiatives in {activeWorkspace?.name ?? "this workspace"}.
              </CardDescription>
            </div>
            <Button asChild variant="ghost" size="sm" className="shrink-0">
              <Link href="/campaigns">
                View all
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="pt-3">
            {campaignAnalyticsQuery.isLoading ? (
              <div className="space-y-2 py-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : campaigns.length === 0 ? (
              <EmptyState
                icon={Megaphone}
                title="No campaigns match this filter"
                description="Create a campaign or switch the record filter to inspect workspace activity."
              />
            ) : (
              <>
                {/* Mobile scannable cards (< sm) */}
                <div className="divide-y divide-border sm:hidden">
                  {campaigns.slice(0, 5).map((camp) => (
                    <div key={camp.campaign_id} className="space-y-2.5 py-3.5 first:pt-1 last:pb-1">
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 space-y-1">
                          <p className="text-sm font-semibold leading-snug text-foreground">
                            {camp.name}
                          </p>
                          <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                            <span>{humanizeEnum(camp.channel)}</span>
                            <DataOriginBadge origin={camp.data_origin} />
                          </div>
                        </div>
                        <StatusBadge status={camp.status} className="shrink-0" />
                      </div>
                      <div className="grid grid-cols-3 gap-2 rounded-md border border-border/70 bg-[#faf8f4] px-3 py-2 text-xs tabular-nums">
                        <div>
                          <p className="text-[10px] tracking-wide text-muted-foreground uppercase">
                            Impressions
                          </p>
                          <p className="font-medium text-foreground">
                            {formatCompactNumber(camp.impressions)}
                          </p>
                        </div>
                        <div>
                          <p className="text-[10px] tracking-wide text-muted-foreground uppercase">
                            Revenue
                          </p>
                          <p className="font-medium text-foreground">
                            {formatCurrency(camp.revenue)}
                          </p>
                        </div>
                        <div>
                          <p className="text-[10px] tracking-wide text-muted-foreground uppercase">
                            ROAS
                          </p>
                          <p className="font-medium text-foreground">{camp.roas.toFixed(2)}x</p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Tablet & Desktop Table (sm+) */}
                <div className="hidden sm:block">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Campaign</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead className="text-right">Impressions</TableHead>
                        <TableHead className="text-right">Revenue</TableHead>
                        <TableHead className="text-right">ROAS</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {campaigns.slice(0, 5).map((camp) => (
                        <TableRow key={camp.campaign_id}>
                          <TableCell>
                            <div className="space-y-1">
                              <p className="font-medium text-foreground">{camp.name}</p>
                              <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                                <span>{humanizeEnum(camp.channel)}</span>
                                <DataOriginBadge origin={camp.data_origin} />
                              </div>
                            </div>
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={camp.status} />
                          </TableCell>
                          <TableCell className="text-right">
                            {formatCompactNumber(camp.impressions)}
                          </TableCell>
                          <TableCell className="text-right font-medium text-foreground">
                            {formatCurrency(camp.revenue)}
                          </TableCell>
                          <TableCell className="text-right">{camp.roas.toFixed(2)}x</TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              </>
            )}
          </CardContent>
        </Card>

        {/* Secondary Analytics & Service Status: 2-column grid on Tablet, stacked on Desktop */}
        <div className="grid min-w-0 gap-6 md:grid-cols-2 lg:col-span-5 lg:grid-cols-1">
          <Card className="min-w-0">
            <CardHeader className="flex flex-row items-center justify-between border-b border-border/70">
              <div>
                <CardTitle className="font-editorial text-lg font-normal">
                  Creator Community Mix
                </CardTitle>
                <CardDescription>Roster representation by organic channel.</CardDescription>
              </div>
              <Button asChild variant="ghost" size="sm">
                <Link href="/creators">
                  <Users className="h-3.5 w-3.5" aria-hidden="true" />
                  Roster
                </Link>
              </Button>
            </CardHeader>
            <CardContent className="pt-4">
              {creatorAnalyticsQuery.isLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-6 w-full" />
                  <Skeleton className="h-6 w-full" />
                </div>
              ) : !creatorStats || creatorStats.platform_distribution.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No creators match the selected filter yet.
                </p>
              ) : (
                <div className="space-y-3">
                  {creatorStats.platform_distribution.map((row) => (
                    <div
                      key={row.platform}
                      className="flex items-center justify-between border-b border-border/60 pb-2.5 text-xs last:border-b-0 last:pb-0"
                    >
                      <div className="space-y-0.5">
                        <p className="font-medium text-foreground">{humanizeEnum(row.platform)}</p>
                        <p className="text-muted-foreground">
                          {row.active_count} active of {row.creators_count} creators
                        </p>
                      </div>
                      <div className="text-right tabular-nums">
                        <p className="font-medium text-foreground">
                          {formatPercent(row.average_engagement_rate)} eng.
                        </p>
                        <p className="text-muted-foreground">
                          {formatCompactNumber(row.total_followers)} followers
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="min-w-0">
            <CardHeader className="border-b border-border/70">
              <CardTitle className="font-editorial text-lg font-normal">
                Studio Services &amp; Data Scope
              </CardTitle>
              <CardDescription>
                Live workspace service connectivity and publishing readiness.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3.5 pt-4">
              {capabilitiesQuery.isLoading ? (
                <Skeleton className="h-12 w-full" />
              ) : capabilitiesQuery.data ? (
                <>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(capabilitiesQuery.data.integrations).map(([key, item]) => (
                      <IntegrationPill
                        key={key}
                        name={item.name}
                        state={item.status}
                        hint={item.setup_hint}
                      />
                    ))}
                  </div>
                  <div className="rounded-md border border-border bg-[#f6f3ec] p-3 text-xs text-muted-foreground">
                    <p className="font-medium text-foreground">Social Channel Publishing</p>
                    <p className="mt-1">
                      {Object.entries(capabilitiesQuery.data.external_publishing)
                        .map(
                          ([channel, info]) =>
                            `${humanizeEnum(channel)}: ${info.connected ? "Connected" : "Not connected"}`,
                        )
                        .join(" · ")}
                    </p>
                  </div>
                  {summary ? (
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        Demo records: {summary.data_origin_breakdown.demo_seed_campaigns} campaigns,{" "}
                        {summary.data_origin_breakdown.demo_seed_creators} creators
                      </span>
                      <Link
                        href="/settings"
                        className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                      >
                        <BookOpen className="h-3 w-3" aria-hidden="true" />
                        Settings
                      </Link>
                    </div>
                  ) : null}
                </>
              ) : (
                <p className="text-xs text-muted-foreground">
                  Service readiness details are currently unavailable.
                </p>
              )}
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}
