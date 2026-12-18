"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { BookOpen, MessageSquareText, Send, ShieldCheck, Wrench } from "lucide-react";

import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { IntegrationPill } from "@/components/common/integration-pill";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, assistantApi, systemApi } from "@/lib/api/client";
import { formatDateTime } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";

export function AssistantView() {
  const { activeWorkspace } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const [draftPrompt, setDraftPrompt] = React.useState("");

  const sessionsQuery = useQuery({
    queryKey: ["assistant-sessions", workspaceId],
    queryFn: ({ signal }) => assistantApi.listSessions(workspaceId, { page: 1, page_size: 10 }, signal),
    enabled: Boolean(workspaceId),
  });

  const toolsQuery = useQuery({
    queryKey: ["assistant-tools", workspaceId],
    queryFn: ({ signal }) => assistantApi.listTools(workspaceId, signal),
    enabled: Boolean(workspaceId),
  });

  const pendingActionsQuery = useQuery({
    queryKey: ["assistant-pending-actions", workspaceId],
    queryFn: ({ signal }) =>
      assistantApi.listPendingActions(workspaceId, { status: "pending", page: 1, page_size: 10 }, signal),
    enabled: Boolean(workspaceId),
  });

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const sessions = sessionsQuery.data?.items ?? [];
  const tools = toolsQuery.data ?? [];
  const pendingActions = pendingActionsQuery.data?.items ?? [];
  const groqStatus = capabilitiesQuery.data?.integrations.groq;

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Assistant"
        description="Workspace-scoped RAG Q&A, operational tool calling, and Human-in-the-Loop write confirmations."
        actions={
          groqStatus ? <IntegrationPill name={groqStatus.name} state={groqStatus.status} /> : null
        }
      />

      {sessionsQuery.isError ? (
        <ErrorState
          message={
            sessionsQuery.error instanceof ApiError
              ? sessionsQuery.error.message
              : "Failed to load assistant workspace data."
          }
          onRetry={() => void sessionsQuery.refetch()}
        />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left sidebar: Sessions + Registered Tool Catalog */}
        <div className="space-y-6 lg:col-span-4">
          <Card>
            <CardHeader>
              <CardTitle>Conversation Sessions</CardTitle>
              <CardDescription>Recent assistant threads in this workspace.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {sessionsQuery.isLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : sessions.length === 0 ? (
                <p className="text-xs text-slate-500">No saved conversation sessions yet.</p>
              ) : (
                sessions.map((sess) => (
                  <div
                    key={sess.id}
                    className="rounded-md border border-border bg-slate-50/70 px-3 py-2 text-xs"
                  >
                    <p className="truncate font-medium text-slate-900">{sess.title}</p>
                    <p className="mt-0.5 text-slate-500">
                      {sess.message_count} messages • {formatDateTime(sess.updated_at)}
                    </p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Wrench className="h-4 w-4 text-slate-500" aria-hidden="true" />
                Registered Tool Registry
              </CardTitle>
              <CardDescription>Allowlisted tools available to Groq.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {toolsQuery.isLoading ? (
                <Skeleton className="h-32 w-full" />
              ) : (
                tools.map((tool) => (
                  <div
                    key={tool.name}
                    className="flex items-center justify-between gap-2 rounded-md border border-border px-2.5 py-2 text-xs"
                  >
                    <span className="truncate font-mono text-[11px] font-medium text-slate-800">
                      {tool.name}
                    </span>
                    <div className="flex shrink-0 items-center gap-1">
                      <Badge
                        variant={tool.mode === "write" ? "warning" : "neutral"}
                        className="text-[10px]"
                      >
                        {tool.mode === "write" ? "HITL Write" : "Read"}
                      </Badge>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>

        {/* Center/Right: Conversation Layout, Citations Foundation, and HITL Pending Queue */}
        <div className="space-y-6 lg:col-span-8">
          {/* Pending HITL Actions Queue */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                Pending Confirmation Queue
              </CardTitle>
              <CardDescription>
                Write operations proposed by AI always require explicit confirmation before executing.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {pendingActionsQuery.isLoading ? (
                <Skeleton className="h-16 w-full" />
              ) : pendingActions.length === 0 ? (
                <p className="text-xs text-slate-500">
                  No pending HITL actions awaiting confirmation in this workspace.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {pendingActions.map((act) => (
                    <div
                      key={act.id}
                      className="flex flex-col gap-2 rounded-md border border-amber-200 bg-amber-50/50 p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono font-semibold text-slate-900">
                            {act.tool_name}
                          </span>
                          <StatusBadge status={act.status} />
                        </div>
                        <p className="text-slate-700">{act.impact_summary}</p>
                        <p className="text-slate-500">Expires: {formatDateTime(act.expires_at)}</p>
                      </div>
                      <Badge variant="outline">Confirm/Reject wired in Milestone 6</Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Conversation Shell + Source Citation Layout */}
          <Card className="flex min-h-[420px] flex-col">
            <CardHeader className="border-b border-border">
              <CardTitle>Assistant Workspace</CardTitle>
              <CardDescription>
                Interactive multi-turn chat, live tool execution badges, clickable citations, and HITL confirmation controls will be wired in Milestone 6.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-1 flex-col justify-between gap-4 pt-5">
              <div className="space-y-4">
                <EmptyState
                  icon={MessageSquareText}
                  title="Conversation Shell Ready"
                  description="Backend endpoints (/api/v1/assistant/chat, /actions/{id}/confirm, /actions/{id}/reject) are active. Interactive streaming/message turns connect in Milestone 6."
                />

                <div className="rounded-md border border-border bg-slate-50/70 p-3.5 text-xs text-slate-600">
                  <div className="flex items-center gap-1.5 font-medium text-slate-800">
                    <BookOpen className="h-3.5 w-3.5 text-slate-500" aria-hidden="true" />
                    Source Citations & Provenance Area
                  </div>
                  <p className="mt-1">
                    Grounded responses display workspace document citations (filename, page number, relevance score, and excerpt) separately from generated answers.
                  </p>
                </div>
              </div>

              <form
                onSubmit={(e) => e.preventDefault()}
                className="space-y-2 border-t border-border pt-4"
              >
                <Textarea
                  value={draftPrompt}
                  onChange={(e) => setDraftPrompt(e.target.value)}
                  placeholder="Ask about brand guidelines, inspect campaign ROAS, or propose a content task (Milestone 6 interactive chat)..."
                  aria-label="Assistant message input"
                  rows={2}
                />
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] text-slate-500">
                    Read-only tools run immediately; write tools require HITL approval.
                  </span>
                  <Button type="submit" size="sm" disabled title="Chat submission wires in Milestone 6">
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    Send (Milestone 6)
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
