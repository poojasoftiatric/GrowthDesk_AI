"use client";

import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";

import { ErrorState } from "@/components/common/error-state";
import { IntegrationPill } from "@/components/common/integration-pill";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { ApiError, systemApi } from "@/lib/api/client";
import { humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";

export function SettingsView() {
  const { session, activeWorkspace } = useAuth();

  const healthQuery = useQuery({
    queryKey: ["system-health-probe"],
    queryFn: ({ signal }) => systemApi.getHealth(true, signal),
    staleTime: 30_000,
  });

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities-settings"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const handleProbe = () => {
    void healthQuery.refetch();
    void capabilitiesQuery.refetch();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Settings"
        description="Active workspace isolation settings, account permissions, and live external integration probes."
        actions={
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleProbe}
            disabled={healthQuery.isFetching}
          >
            <RefreshCw
              className={healthQuery.isFetching ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"}
              aria-hidden="true"
            />
            Probe Integrations
          </Button>
        }
      />

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Authenticated User</CardTitle>
            <CardDescription>Current account profile resolved from HttpOnly session.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-sm">
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-slate-500">Full Name</span>
              <span className="font-medium text-slate-900">{session?.user.full_name ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-slate-500">Email</span>
              <span className="font-medium text-slate-900">{session?.user.email ?? "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Platform Role</span>
              <StatusBadge status={session?.user.role ?? "marketing_team"} />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active Workspace Isolation</CardTitle>
            <CardDescription>All API reads, S3 keys, and Pinecone queries scope to this workspace.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 text-sm">
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-slate-500">Workspace</span>
              <span className="font-medium text-slate-900">{activeWorkspace?.name ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-slate-500">Slug</span>
              <span className="font-mono text-xs text-slate-800">{activeWorkspace?.slug ?? "—"}</span>
            </div>
            <div className="flex justify-between border-b border-border pb-2">
              <span className="text-slate-500">Pinecone Namespace</span>
              <span className="font-mono text-xs text-slate-800">
                {activeWorkspace?.pinecone_namespace ?? "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Workspace Member Role</span>
              <span className="font-medium text-slate-900">
                {humanizeEnum(activeWorkspace?.member_role)}
              </span>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Service & Integration Diagnostics</CardTitle>
          <CardDescription>
            Real connectivity status for PostgreSQL, Groq, Pinecone, and Amazon S3. Unconfigured credentials are reported honestly.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {healthQuery.isError ? (
            <ErrorState
              message={
                healthQuery.error instanceof ApiError
                  ? healthQuery.error.message
                  : "Unable to probe system health."
              }
              onRetry={handleProbe}
            />
          ) : healthQuery.isLoading ? (
            <Skeleton className="h-36 w-full" />
          ) : healthQuery.data ? (
            <div className="grid gap-3 md:grid-cols-2">
              {Object.entries(healthQuery.data.integrations).map(([key, integration]) => (
                <div key={key} className="space-y-2 rounded-md border border-border p-3.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <IntegrationPill
                      name={integration.name}
                      state={integration.status}
                      hint={integration.setup_hint}
                    />
                    {integration.latency_ms !== null ? (
                      <span className="text-slate-500 tabular-nums">
                        {integration.latency_ms} ms
                      </span>
                    ) : null}
                  </div>
                  <p className="text-slate-700">{integration.message}</p>
                  {integration.setup_hint ? (
                    <p className="text-slate-500">Hint: {integration.setup_hint}</p>
                  ) : null}
                </div>
              ))}
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
