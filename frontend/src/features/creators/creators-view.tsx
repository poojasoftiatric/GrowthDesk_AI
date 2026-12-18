"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Search, UserPlus, Users } from "lucide-react";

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
import { ApiError, creatorsApi } from "@/lib/api/client";
import {
  formatCompactNumber,
  formatCurrency,
  formatPercent,
  humanizeEnum,
} from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type { CreatorPlatform, CreatorStatus } from "@/types/api";

export function CreatorsView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const [search, setSearch] = React.useState("");
  const [platformFilter, setPlatformFilter] = React.useState("all");
  const [statusFilter, setStatusFilter] = React.useState("all");
  const [page, setPage] = React.useState(1);
  const [addInfoOpen, setAddInfoOpen] = React.useState(false);

  const query = useQuery({
    queryKey: ["creators", workspaceId, search, platformFilter, statusFilter, page],
    queryFn: ({ signal }) =>
      creatorsApi.list(
        workspaceId,
        {
          search: search.trim() || undefined,
          platform: platformFilter === "all" ? undefined : (platformFilter as CreatorPlatform),
          status: statusFilter === "all" ? undefined : (statusFilter as CreatorStatus),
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
        title="Creators"
        description="Manage vetted marketing creators, niche alignment, engagement benchmarks, and active assignments."
        actions={
          <Button type="button" size="sm" onClick={() => setAddInfoOpen(true)}>
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            Add Creator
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
                placeholder="Search creators by name, handle, or niche..."
                aria-label="Search creators"
                className="pl-9"
              />
            </div>

            <div className="flex flex-wrap gap-2">
              <Select
                value={platformFilter}
                onValueChange={(val) => {
                  setPlatformFilter(val);
                  setPage(1);
                }}
              >
                <SelectTrigger className="w-36" aria-label="Filter creator platform">
                  <SelectValue placeholder="All platforms" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All platforms</SelectItem>
                  <SelectItem value="instagram">Instagram</SelectItem>
                  <SelectItem value="tiktok">TikTok</SelectItem>
                  <SelectItem value="youtube">YouTube</SelectItem>
                  <SelectItem value="linkedin">LinkedIn</SelectItem>
                </SelectContent>
              </Select>

              <Select
                value={statusFilter}
                onValueChange={(val) => {
                  setStatusFilter(val);
                  setPage(1);
                }}
              >
                <SelectTrigger className="w-36" aria-label="Filter creator status">
                  <SelectValue placeholder="All statuses" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All statuses</SelectItem>
                  <SelectItem value="prospect">Prospect</SelectItem>
                  <SelectItem value="outreach">Outreach</SelectItem>
                  <SelectItem value="active">Active</SelectItem>
                  <SelectItem value="paused">Paused</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>

          {query.isError ? (
            <ErrorState
              message={query.error instanceof ApiError ? query.error.message : "Failed to load creators."}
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
              icon={Users}
              title="No matching creators found"
              description="Try clearing search filters or seeding demo creators for this workspace."
            />
          ) : (
            <>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Creator</TableHead>
                    <TableHead>Platform</TableHead>
                    <TableHead>Niche</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Followers</TableHead>
                    <TableHead className="text-right">Engagement</TableHead>
                    <TableHead className="text-right">Avg CPM</TableHead>
                    <TableHead className="text-right">Active Deals</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {items.map((creator) => (
                    <TableRow key={creator.id}>
                      <TableCell>
                        <div className="space-y-0.5">
                          <p className="font-medium text-slate-900">{creator.name}</p>
                          <div className="flex items-center gap-1.5 text-xs text-slate-500">
                            <span>{creator.handle}</span>
                            <DataOriginBadge origin={creator.data_origin} />
                          </div>
                        </div>
                      </TableCell>
                      <TableCell>{humanizeEnum(creator.platform)}</TableCell>
                      <TableCell>{creator.niche}</TableCell>
                      <TableCell>
                        <StatusBadge status={creator.status} />
                      </TableCell>
                      <TableCell className="text-right">
                        {formatCompactNumber(creator.followers_count)}
                      </TableCell>
                      <TableCell className="text-right">
                        {formatPercent(creator.engagement_rate)}
                      </TableCell>
                      <TableCell className="text-right">{formatCurrency(creator.avg_cpm)}</TableCell>
                      <TableCell className="text-right">{creator.active_assignments_count}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>

              {query.data && query.data.total_pages > 1 ? (
                <div className="mt-4 flex items-center justify-between border-t border-border pt-3 text-xs text-slate-600">
                  <span>
                    Page {query.data.page} of {query.data.total_pages} ({query.data.total} creators)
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

      <Dialog open={addInfoOpen} onOpenChange={setAddInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Creator Onboarding</DialogTitle>
            <DialogDescription>
              Full creator creation (`POST /api/v1/creators`) and profile editing forms will be wired in Milestone 6.
            </DialogDescription>
          </DialogHeader>
        </DialogContent>
      </Dialog>
    </div>
  );
}
