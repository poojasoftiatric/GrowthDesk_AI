"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Megaphone, Plus, Search } from "lucide-react";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ApiError, campaignsApi } from "@/lib/api/client";
import {
  formatCompactNumber,
  formatCurrency,
  formatDate,
  humanizeEnum,
} from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type { CampaignRead, CampaignStatus, MarketingChannel } from "@/types/api";

export function CampaignsView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const [search, setSearch] = React.useState("");
  const [statusFilter, setStatusFilter] = React.useState<string>("all");
  const [channelFilter, setChannelFilter] = React.useState<string>("all");
  const [page, setPage] = React.useState(1);
  const [selectedCampaign, setSelectedCampaign] = React.useState<CampaignRead | null>(null);
  const [createInfoOpen, setCreateInfoOpen] = React.useState(false);

  const query = useQuery({
    queryKey: ["campaigns", workspaceId, search, statusFilter, channelFilter, page],
    queryFn: ({ signal }) =>
      campaignsApi.list(
        workspaceId,
        {
          search: search.trim() || undefined,
          status: statusFilter === "all" ? undefined : (statusFilter as CampaignStatus),
          channel: channelFilter === "all" ? undefined : (channelFilter as MarketingChannel),
          page,
          page_size: 12,
        },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const items = query.data?.items ?? [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Campaigns"
        description="Monitor workspace marketing campaigns, budgets, channels, and tracked performance."
        actions={
          <Button type="button" size="sm" onClick={() => setCreateInfoOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            New Campaign
          </Button>
        }
      />

      <Card>
        <CardContent className="pt-5">
          <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search
                className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400"
                aria-hidden="true"
              />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                placeholder="Search campaigns by name or target audience..."
                aria-label="Search campaigns"
                className="pl-9"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <Select
                value={statusFilter}
                onValueChange={(val) => {
                  setStatusFilter(val);
                  setPage(1);
                }}
              >
                <SelectTrigger className="w-36" aria-label="Filter campaign status">
                  <SelectValue placeholder="All statuses" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All statuses</SelectItem>
                  <SelectItem value="draft">Draft</SelectItem>
                  <SelectItem value="active">Active</SelectItem>
                  <SelectItem value="paused">Paused</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                </SelectContent>
              </Select>

              <Select
                value={channelFilter}
                onValueChange={(val) => {
                  setChannelFilter(val);
                  setPage(1);
                }}
              >
                <SelectTrigger className="w-40" aria-label="Filter marketing channel">
                  <SelectValue placeholder="All channels" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All channels</SelectItem>
                  <SelectItem value="instagram">Instagram</SelectItem>
                  <SelectItem value="tiktok">TikTok</SelectItem>
                  <SelectItem value="youtube">YouTube</SelectItem>
                  <SelectItem value="linkedin">LinkedIn</SelectItem>
                  <SelectItem value="email">Email</SelectItem>
                  <SelectItem value="multi_channel">Multi Channel</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {query.isError ? (
            <ErrorState
              message={query.error instanceof ApiError ? query.error.message : "Failed to load campaigns."}
              onRetry={() => void query.refetch()}
            />
          ) : query.isLoading ? (
            <div className="space-y-2.5">
              {Array.from({ length: 5 }).map((_, idx) => (
                <Skeleton key={idx} className="h-12 w-full" />
              ))}
            </div>
          ) : items.length === 0 ? (
            <EmptyState
              icon={Megaphone}
              title="No matching campaigns found"
              description="Try adjusting your filters or seed demo campaigns in this workspace."
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Campaign</TableHead>
                    <TableHead>Channel</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Budget</TableHead>
                    <TableHead className="text-right">Spend</TableHead>
                    <TableHead className="text-right">Impressions</TableHead>
                    <TableHead className="text-right">ROAS</TableHead>
                    <TableHead className="text-right">Timeline</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((camp) => (
                    <TableRow
                      key={camp.id}
                      onClick={() => setSelectedCampaign(camp)}
                      className="cursor-pointer"
                    >
                      <TableCell>
                        <div className="space-y-0.5">
                          <p className="font-medium text-slate-900">{camp.name}</p>
                          <div className="flex items-center gap-1.5 text-xs text-slate-500">
                            <span>{humanizeEnum(camp.objective)}</span>
                            <DataOriginBadge origin={camp.data_origin} />
                          </div>
                        </div>
                      </TableCell>
                      <TableCell>{humanizeEnum(camp.channel)}</TableCell>
                      <TableCell>
                        <StatusBadge status={camp.status} />
                      </TableCell>
                      <TableCell className="text-right">{formatCurrency(camp.budget)}</TableCell>
                      <TableCell className="text-right">
                        {formatCurrency(
                          Number(camp.metrics_summary.tracked_spend) > 0
                            ? camp.metrics_summary.tracked_spend
                            : camp.spent,
                        )}
                      </TableCell>
                      <TableCell className="text-right">
                        {formatCompactNumber(camp.metrics_summary.impressions)}
                      </TableCell>
                      <TableCell className="text-right font-medium text-slate-900">
                        {camp.metrics_summary.roas.toFixed(2)}x
                      </TableCell>
                      <TableCell className="text-right text-xs text-slate-500">
                        {formatDate(camp.start_date)} – {formatDate(camp.end_date)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {query.data && query.data.total_pages > 1 ? (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-slate-600">
                  <span>
                    Page {query.data.page} of {query.data.total_pages} ({query.data.total} campaigns)
                  </span>
                  <div className="flex gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={page <= 1}
                      onClick={() => setPage((p) => p - 1)}
                    >
                      Previous
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={page >= query.data.total_pages}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </Button>
                  </div>
                </div>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={Boolean(selectedCampaign)} onOpenChange={(open) => !open && setSelectedCampaign(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{selectedCampaign?.name}</DialogTitle>
            <DialogDescription>
              {selectedCampaign ? `${humanizeEnum(selectedCampaign.objective)} • ${humanizeEnum(selectedCampaign.channel)}` : ""}
            </DialogDescription>
          </DialogHeader>
          {selectedCampaign ? (
            <div className="space-y-3 text-sm">
              <div className="flex items-center gap-2">
                <StatusBadge status={selectedCampaign.status} />
                <DataOriginBadge origin={selectedCampaign.data_origin} />
              </div>
              <div className="rounded-md border border-border bg-slate-50 p-3">
                <p className="text-xs font-medium text-slate-500">Target Audience</p>
                <p className="mt-1 text-slate-800">{selectedCampaign.target_audience}</p>
              </div>
              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-md border border-border p-2.5">
                  <p className="text-slate-500">Assigned Creators</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-900">
                    {selectedCampaign.assigned_creators_count}
                  </p>
                </div>
                <div className="rounded-md border border-border p-2.5">
                  <p className="text-slate-500">Conversions</p>
                  <p className="mt-0.5 text-sm font-semibold text-slate-900">
                    {selectedCampaign.metrics_summary.conversions}
                  </p>
                </div>
              </div>
              <p className="text-xs text-slate-500">
                Full campaign editing and creator deliverable assignment forms are scheduled for Milestone 6 (`PATCH /api/v1/campaigns/{'{id}'}`).
              </p>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <Dialog open={createInfoOpen} onOpenChange={setCreateInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Create Campaign Workflow</DialogTitle>
            <DialogDescription>
              Milestone 5 provides the workspace campaign directory and inspection foundation. Full campaign creation (`POST /api/v1/campaigns`), editing, and creator deliverable management will be connected in Milestone 6.
            </DialogDescription>
          </DialogHeader>
        </DialogContent>
      </Dialog>
    </div>
  );
}
