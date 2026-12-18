"use client";

import { useQuery } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/common/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, dashboardApi } from "@/lib/api/client";
import {
  formatCompactNumber,
  formatCurrency,
  formatPercent,
  humanizeEnum,
} from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";

export function AnalyticsView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";

  const campaignQuery = useQuery({
    queryKey: ["analytics-campaigns", workspaceId],
    queryFn: ({ signal }) => dashboardApi.getCampaignAnalytics(workspaceId, { page: 1, page_size: 20 }, signal),
    enabled: Boolean(workspaceId),
  });

  const creatorQuery = useQuery({
    queryKey: ["analytics-creators", workspaceId],
    queryFn: ({ signal }) => dashboardApi.getCreatorAnalytics(workspaceId, undefined, signal),
    enabled: Boolean(workspaceId),
  });

  const contentQuery = useQuery({
    queryKey: ["analytics-content", workspaceId],
    queryFn: ({ signal }) => dashboardApi.getContentAnalytics(workspaceId, undefined, signal),
    enabled: Boolean(workspaceId),
  });

  const channelData = (campaignQuery.data?.channel_breakdown ?? []).map((item) => ({
    channel: humanizeEnum(item.channel),
    spend: Number(item.spend) || 0,
    revenue: Number(item.revenue) || 0,
    roas: item.roas,
  }));

  const summary = campaignQuery.data?.summary;
  const creatorData = creatorQuery.data;
  const contentData = contentQuery.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        description="Channel attribution, creator roster distribution, and content workflow reporting from PostgreSQL records."
      />

      {campaignQuery.isError ? (
        <ErrorState
          message={
            campaignQuery.error instanceof ApiError
              ? campaignQuery.error.message
              : "Failed to load campaign analytics."
          }
          onRetry={() => void campaignQuery.refetch()}
        />
      ) : null}

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {campaignQuery.isLoading ? (
          Array.from({ length: 4 }).map((_, i) => (
            <Card key={i}>
              <CardContent className="pt-5">
                <Skeleton className="h-14 w-full" />
              </CardContent>
            </Card>
          ))
        ) : summary ? (
          <>
            <Card>
              <CardHeader className="pb-1.5">
                <CardDescription>Total Tracked Revenue</CardDescription>
                <CardTitle className="text-2xl tabular-nums">
                  {formatCurrency(summary.total_revenue)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600 tabular-nums">
                {summary.blended_roas.toFixed(2)}x blended ROAS
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-1.5">
                <CardDescription>Click-Through Rate</CardDescription>
                <CardTitle className="text-2xl tabular-nums">
                  {formatPercent(summary.ctr_percent)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600 tabular-nums">
                {formatCompactNumber(summary.total_clicks)} clicks /{" "}
                {formatCompactNumber(summary.total_impressions)} impressions
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-1.5">
                <CardDescription>Cost Per Acquisition</CardDescription>
                <CardTitle className="text-2xl tabular-nums">
                  {formatCurrency(summary.cpa)}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-600 tabular-nums">
                {formatCompactNumber(summary.total_conversions)} conversions tracked
              </CardContent>
            </Card>
            <Card>
              <CardHeader className="pb-1.5">
                <CardDescription>Reach Metric</CardDescription>
                <CardTitle className="text-2xl text-slate-500">Unavailable</CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-slate-500">
                `reach` is not stored in `campaign_metrics`.
              </CardContent>
            </Card>
          </>
        ) : null}
      </section>

      <div className="grid gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Channel Spend vs Revenue</CardTitle>
            <CardDescription>Aggregated SQL performance across active marketing channels.</CardDescription>
          </CardHeader>
          <CardContent>
            {campaignQuery.isLoading ? (
              <Skeleton className="h-72 w-full" />
            ) : channelData.length === 0 ? (
              <EmptyState
                icon={BarChart3}
                title="No channel metrics available"
                description="Channel spend and revenue bars populate when campaigns have metric records."
              />
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={channelData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis
                      dataKey="channel"
                      tick={{ fontSize: 11, fill: "#64748b" }}
                      tickLine={false}
                      axisLine={{ stroke: "#e2e8f0" }}
                    />
                    <YAxis
                      tick={{ fontSize: 11, fill: "#64748b" }}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(v: number) => `$${formatCompactNumber(v)}`}
                    />
                    <Tooltip
                      formatter={(val, name) => [
                        formatCurrency(typeof val === "number" ? val : Number(val ?? 0)),
                        name === "revenue" ? "Revenue" : "Spend",
                      ]}
                    />
                    <Bar dataKey="spend" name="spend" fill="#94a3b8" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="revenue" name="revenue" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Creator Platform Distribution</CardTitle>
            <CardDescription>
              {creatorData
                ? `${creatorData.total_creators} creators • ${formatCompactNumber(creatorData.total_followers)} combined followers`
                : "Creator metrics across platforms."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {creatorQuery.isLoading ? (
              <Skeleton className="h-40 w-full" />
            ) : !creatorData || creatorData.platform_distribution.length === 0 ? (
              <p className="text-xs text-slate-500">No creator distribution data yet.</p>
            ) : (
              creatorData.platform_distribution.map((row) => (
                <div
                  key={row.platform}
                  className="flex items-center justify-between rounded-md border border-border px-3 py-2 text-sm"
                >
                  <div>
                    <p className="font-medium text-slate-900">{humanizeEnum(row.platform)}</p>
                    <p className="text-xs text-slate-500">
                      {row.active_count} active • {formatCompactNumber(row.total_followers)} followers
                    </p>
                  </div>
                  <div className="text-right tabular-nums">
                    <p className="font-semibold text-slate-900">{row.creators_count}</p>
                    <p className="text-xs text-slate-500">
                      {formatPercent(row.average_engagement_rate)} eng
                    </p>
                  </div>
                </div>
              ))
            )}
            {contentData ? (
              <p className="border-t border-border pt-3 text-xs text-slate-500">
                {contentData.performance_metrics_note}
              </p>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
