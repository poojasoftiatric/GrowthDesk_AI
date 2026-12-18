"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clapperboard,
  Clock,
  History,
  MessageSquareWarning,
  Send,
  UserCheck,
  Users,
} from "lucide-react";
import { toast } from "sonner";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { StatusBadge } from "@/components/common/status-badge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  classifyKnowledgeProvenance,
  inferFormatBadgeLabel,
  parseConceptCards,
  parseHookCards,
  parseScriptProductionSheet,
  parseStructuredSections,
} from "@/features/content/video-studio-utils";
import { describeDeliverableStage, formatActorReference } from "@/features/pipeline/pipeline-utils";
import { ApiError, campaignsApi, contentApi } from "@/lib/api/client";
import { formatDate, formatDateTime, humanizeEnum } from "@/lib/utils/format";
import type { CampaignRead, ContentRead, ContentRevisionRead } from "@/types/api";

interface EditorialReviewDialogProps {
  workspaceId: string;
  currentUserId: string | null;
  currentUserName: string | null;
  isWorkspaceAdmin: boolean;
  item: ContentRead | null;
  campaigns: CampaignRead[];
  onClose: () => void;
  onUpdated: (updated: ContentRead) => void;
  onRequestHandoff: (item: ContentRead) => void;
}

export function EditorialReviewDialog({
  workspaceId,
  currentUserId,
  currentUserName,
  isWorkspaceAdmin,
  item,
  campaigns,
  onClose,
  onUpdated,
  onRequestHandoff,
}: EditorialReviewDialogProps) {
  const queryClient = useQueryClient();
  const [innerTab, setInnerTab] = React.useState<"sheet" | "revisions" | "handoff">("sheet");
  const [expandedRevId, setExpandedRevId] = React.useState<string | null>(null);
  const [approveNotes, setApproveNotes] = React.useState("");
  const [changesMode, setChangesMode] = React.useState(false);
  const [changeFeedback, setChangeFeedback] = React.useState("");

  React.useEffect(() => {
    setInnerTab("sheet");
    setExpandedRevId(null);
    setApproveNotes("");
    setChangesMode(false);
    setChangeFeedback("");
  }, [item?.id]);

  const detailQuery = useQuery({
    queryKey: ["pipeline-content-detail", workspaceId, item?.id],
    queryFn: ({ signal }) => contentApi.getDetail(workspaceId, item!.id, signal),
    enabled: Boolean(workspaceId && item?.id),
  });

  const campaignDetailQuery = useQuery({
    queryKey: ["pipeline-campaign-detail", workspaceId, item?.campaign_id],
    queryFn: ({ signal }) => campaignsApi.getDetail(workspaceId, item!.campaign_id!, signal),
    enabled: Boolean(workspaceId && item?.campaign_id),
  });

  const detail = detailQuery.data ?? item;

  const invalidateAll = async (contentId: string) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["pipeline-contents", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["content-list", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["pipeline-content-detail", workspaceId, contentId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard-content", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard-content-queue", workspaceId] }),
    ]);
  };

  const submitMutation = useMutation({
    mutationFn: async () => contentApi.submitReview(workspaceId, detail!.id),
    onSuccess: async (updated) => {
      toast.success("Submitted for editorial review.");
      onUpdated(updated);
      await invalidateAll(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to submit for review.");
    },
  });

  const approveMutation = useMutation({
    mutationFn: async () =>
      contentApi.approve(workspaceId, detail!.id, approveNotes.trim() || undefined),
    onSuccess: async (updated) => {
      toast.success("Content approved.");
      onUpdated(updated);
      await invalidateAll(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to approve content.");
    },
  });

  const requestChangesMutation = useMutation({
    mutationFn: async () => contentApi.requestChanges(workspaceId, detail!.id, changeFeedback.trim()),
    onSuccess: async (updated) => {
      toast.success("Returned to draft with editorial feedback.");
      setChangesMode(false);
      setChangeFeedback("");
      onUpdated(updated);
      await invalidateAll(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to request changes.");
    },
  });

  const archiveMutation = useMutation({
    mutationFn: async () => contentApi.archive(workspaceId, detail!.id),
    onSuccess: async (updated) => {
      toast.success("Content archived.");
      onUpdated(updated);
      await invalidateAll(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to archive content.");
    },
  });

  if (!detail) return null;

  const formatLabel = inferFormatBadgeLabel(detail.prompt_brief, detail.content_type);
  const linkedCampaign = campaigns.find((c) => c.id === detail.campaign_id);
  const conceptCards = parseConceptCards(detail.generated_body);
  const hookCards = conceptCards.length === 0 ? parseHookCards(detail.generated_body) : [];
  const productionSheet =
    conceptCards.length === 0 && hookCards.length === 0
      ? parseScriptProductionSheet(detail.generated_body)
      : null;
  const sections = parseStructuredSections(detail.generated_body);
  const revisions: ContentRevisionRead[] = detailQuery.data?.revisions ?? [];
  const provenanceMode = classifyKnowledgeProvenance(detail.rag_sources);
  const campaignAssignments = campaignDetailQuery.data?.creator_assignments ?? [];
  const canArchive =
    detail.status !== "archived" &&
    (isWorkspaceAdmin ||
      (detail.status === "draft" && detail.created_by_user_id === currentUserId));

  const isBusy =
    submitMutation.isPending ||
    approveMutation.isPending ||
    requestChangesMutation.isPending ||
    archiveMutation.isPending;

  return (
    <Dialog open={Boolean(item)} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
        <DialogHeader className="space-y-2 border-b border-border pb-4">
          <div className="flex flex-wrap items-center gap-1.5 pr-6">
            <Badge variant="default" className="text-[11px]">
              {formatLabel}
            </Badge>
            <Badge variant="neutral" className="text-[11px]">
              {humanizeEnum(detail.platform)}
            </Badge>
            <StatusBadge status={detail.status} />
            <DataOriginBadge origin={detail.data_origin} />
          </div>
          <DialogTitle className="font-editorial text-2xl font-normal">
            {linkedCampaign ? linkedCampaign.name : "Standalone Creative Draft"}
          </DialogTitle>
          <DialogDescription className="text-xs leading-relaxed">
            {detail.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "")}
          </DialogDescription>

          <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1 text-[11px] text-muted-foreground">
            <span>
              <strong className="text-foreground">Owner:</strong>{" "}
              {formatActorReference(detail.created_by_user_id, currentUserId, currentUserName)}
            </span>
            {detail.reviewed_by_user_id ? (
              <span>
                <strong className="text-foreground">Reviewed by:</strong>{" "}
                {formatActorReference(detail.reviewed_by_user_id, currentUserId, currentUserName)}
              </span>
            ) : null}
            <span className="tabular-nums">
              <strong className="text-foreground">Updated:</strong> {formatDateTime(detail.updated_at)}
            </span>
          </div>
        </DialogHeader>

        {detail.review_notes ? (
          <div className="flex items-start gap-2 rounded-md border border-[#ecd0ba] bg-[#fdf5ed] p-3 text-xs text-[#7c3912]">
            <MessageSquareWarning className="mt-0.5 h-4 w-4 shrink-0 text-[#9a4616]" aria-hidden="true" />
            <div>
              <p className="font-semibold">Latest Review Feedback</p>
              <p className="mt-0.5">{detail.review_notes}</p>
            </div>
          </div>
        ) : null}

        <Tabs
          value={innerTab}
          onValueChange={(v) => setInnerTab(v as "sheet" | "revisions" | "handoff")}
        >
          <TabsList className="w-full justify-start overflow-x-auto">
            <TabsTrigger value="sheet">Content &amp; Sheet</TabsTrigger>
            <TabsTrigger value="revisions">
              <History className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Revisions ({revisions.length})
            </TabsTrigger>
            <TabsTrigger value="handoff">
              <Users className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Creator Handoff ({campaignAssignments.length})
            </TabsTrigger>
          </TabsList>

          {/* TAB 1: STRUCTURED CONTENT SHEET */}
          <TabsContent value="sheet" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-[#faf8f4] px-3 py-2 text-xs">
              <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                <BookOpen className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                Brand Knowledge
              </span>
              {provenanceMode === "retrieved" ? (
                <Badge variant="success" className="text-[11px]">
                  Brand-Grounded ({detail.rag_sources.length} sources)
                </Badge>
              ) : provenanceMode === "historical" ? (
                <Badge variant="warning" className="text-[11px]">
                  Historical References ({detail.rag_sources.length} docs)
                </Badge>
              ) : (
                <Badge variant="neutral" className="text-[11px]">
                  Generated Without Brand Grounding
                </Badge>
              )}
            </div>

            {conceptCards.length > 0 ? (
              <div className="grid gap-3 sm:grid-cols-2">
                {conceptCards.map((c, idx) => (
                  <div key={`${c.title}-${idx}`} className="rounded-md border border-border bg-card p-3 text-xs space-y-1.5">
                    <p className="font-semibold text-foreground">{c.title}</p>
                    <p><strong className="text-primary">Angle:</strong> {c.creativeAngle}</p>
                    <p><strong className="text-[#9a4616]">Hook:</strong> {c.hook}</p>
                    <p className="text-muted-foreground"><strong>Appeal:</strong> {c.audienceAppeal}</p>
                  </div>
                ))}
              </div>
            ) : hookCards.length > 0 ? (
              <div className="grid gap-2.5 sm:grid-cols-2">
                {hookCards.map((h, idx) => (
                  <div key={`${h.title}-${idx}`} className="rounded-md border border-border bg-card p-3 text-xs space-y-1">
                    <p className="font-semibold text-primary">{h.title}</p>
                    <p className="font-medium text-foreground">“{h.hookLine}”</p>
                    <p className="text-muted-foreground"><strong>Text:</strong> {h.onScreenText}</p>
                  </div>
                ))}
              </div>
            ) : productionSheet ? (
              <div className="space-y-3">
                <div className="rounded-md border border-[#ecd0ba] bg-[#fdf7f2] p-3">
                  <p className="text-[10px] font-semibold tracking-wider text-[#9a4616] uppercase">
                    Opening Hook (0–3s)
                  </p>
                  <p className="mt-1 font-editorial text-base text-foreground">
                    {productionSheet.hook}
                  </p>
                </div>
                {productionSheet.scenes.map((scene) => (
                  <div
                    key={scene.sceneNumber}
                    className="rounded-md border border-border bg-card p-3 text-xs"
                  >
                    <div className="mb-2 flex items-center justify-between gap-2 border-b border-border/70 pb-1.5">
                      <span className="font-semibold text-foreground">
                        Scene {scene.sceneNumber}: {scene.sceneTitle}
                      </span>
                      <Badge variant="outline" className="font-mono text-[10px]">
                        <Clock className="h-3 w-3" aria-hidden="true" />
                        {scene.timestamp}
                      </Badge>
                    </div>
                    <div className="grid gap-2 sm:grid-cols-2">
                      <p>
                        <strong className="text-muted-foreground">Visual:</strong>{" "}
                        {scene.visualDirection}
                      </p>
                      <p>
                        <strong className="text-primary">Dialogue:</strong> {scene.spokenDialogue}
                      </p>
                      <p>
                        <strong className="text-[#9a4616]">On-Screen:</strong> {scene.onScreenText}
                      </p>
                      <p>
                        <strong className="text-muted-foreground">B-Roll:</strong>{" "}
                        {scene.bRollSuggestions}
                      </p>
                    </div>
                  </div>
                ))}
                <div className="rounded-md border border-[#c3d7c7] bg-[#f2f7f3] p-3 text-xs">
                  <strong className="text-primary">Closing CTA:</strong> {productionSheet.cta}
                </div>
              </div>
            ) : sections.length > 1 ? (
              <div className="space-y-2.5">
                {sections.map((sec, idx) => (
                  <div key={`${sec.title}-${idx}`} className="rounded-md border border-border p-3">
                    <p className="text-xs font-semibold text-primary uppercase">{sec.title}</p>
                    <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-foreground">
                      {sec.body}
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-md border border-border bg-[#fcfaf6] p-4 whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                {detail.generated_body}
              </div>
            )}
          </TabsContent>

          {/* TAB 2: REVISION HISTORY & VERSION INSPECTION */}
          <TabsContent value="revisions" className="space-y-3">
            {detailQuery.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : revisions.length === 0 ? (
              <p className="text-xs text-muted-foreground">No revisions recorded yet.</p>
            ) : (
              revisions.map((rev, idx) => {
                const isExpanded = expandedRevId === rev.id;
                return (
                  <div key={rev.id} className="rounded-md border border-border bg-card p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] font-semibold text-foreground">
                          v{idx + 1}
                        </span>
                        <StatusBadge status={rev.previous_status} />
                        <ArrowRight className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                        <StatusBadge status={rev.new_status} />
                        <span className="text-[11px] text-muted-foreground">
                          · {formatActorReference(rev.changed_by_user_id, currentUserId, currentUserName)}
                        </span>
                      </div>
                      <span className="text-[11px] text-muted-foreground tabular-nums">
                        {formatDateTime(rev.created_at)}
                      </span>
                    </div>
                    {rev.note ? (
                      <p className="mt-1.5 font-medium text-foreground">{rev.note}</p>
                    ) : null}
                    <div className="mt-2 flex items-center justify-between">
                      <p className="line-clamp-1 text-[11px] text-muted-foreground">
                        {rev.body_snapshot}
                      </p>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-7 shrink-0 px-2 text-[11px]"
                        onClick={() => setExpandedRevId(isExpanded ? null : rev.id)}
                      >
                        {isExpanded ? (
                          <>
                            Hide version <ChevronUp className="h-3 w-3" />
                          </>
                        ) : (
                          <>
                            Inspect version <ChevronDown className="h-3 w-3" />
                          </>
                        )}
                      </Button>
                    </div>
                    {isExpanded ? (
                      <div className="mt-2 rounded border border-border bg-[#faf8f4] p-3 whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-foreground">
                        {rev.body_snapshot}
                      </div>
                    ) : null}
                  </div>
                );
              })
            )}
          </TabsContent>

          {/* TAB 3: CREATOR HANDOFF & CAMPAIGN DELIVERABLES */}
          <TabsContent value="handoff" className="space-y-4">
            <div className="flex flex-col gap-2 rounded-md border border-border bg-[#f7f4ec] p-3.5 text-xs sm:flex-row sm:items-center sm:justify-between">
              <div className="space-y-0.5">
                <p className="font-semibold text-foreground">
                  {linkedCampaign ? `Campaign: ${linkedCampaign.name}` : "No campaign linked yet"}
                </p>
                <p className="text-muted-foreground">
                  Generated content scripts and creator filming deliverables are tracked separately.
                </p>
              </div>
              {detail.status === "approved" ? (
                <Button
                  type="button"
                  size="sm"
                  onClick={() => onRequestHandoff(detail)}
                  className="shrink-0"
                >
                  <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  Hand Off to Creator
                </Button>
              ) : (
                <Badge variant="neutral" className="shrink-0">
                  Approve content before creator handoff
                </Badge>
              )}
            </div>

            {!detail.campaign_id ? (
              <p className="text-xs text-muted-foreground">
                Link this draft to a campaign in Content Studio or hand off once approved to assign
                a creator deliverable.
              </p>
            ) : campaignDetailQuery.isLoading ? (
              <Skeleton className="h-20 w-full" />
            ) : campaignAssignments.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No creators are currently assigned to {linkedCampaign?.name ?? "this campaign"}.
              </p>
            ) : (
              <div className="divide-y divide-border rounded-md border border-border">
                {campaignAssignments.map((a) => (
                  <div
                    key={a.id}
                    className="flex flex-col gap-2 p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-0.5">
                      <p className="font-medium text-foreground">{a.deliverable_type}</p>
                      <p className="text-muted-foreground">
                        {a.creator_name} ({a.creator_handle}) · {humanizeEnum(a.creator_platform)} ·{" "}
                        {describeDeliverableStage(a.status)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge
                        status={a.status}
                        label={a.status === "published" ? "Production Complete" : undefined}
                      />
                      <span className="text-[11px] text-muted-foreground tabular-nums">
                        Due {formatDate(a.due_date)}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </TabsContent>
        </Tabs>

        {/* Inline Admin Request Changes Box */}
        {changesMode ? (
          <div className="space-y-2 rounded-md border border-[#e8c6c3] bg-[#fdf3f2] p-3">
            <Label htmlFor="pipeline-change-feedback" className="text-xs font-semibold text-[#7f1d1d]">
              Required revision feedback
            </Label>
            <Textarea
              id="pipeline-change-feedback"
              rows={2}
              placeholder="Explain what should be revised before approval..."
              value={changeFeedback}
              onChange={(e) => setChangeFeedback(e.target.value)}
            />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setChangesMode(false)}>
                Cancel
              </Button>
              <Button
                type="button"
                variant="destructive"
                size="sm"
                disabled={changeFeedback.trim().length < 3}
                isLoading={requestChangesMutation.isPending}
                onClick={() => requestChangesMutation.mutate()}
              >
                Return to Draft
              </Button>
            </div>
          </div>
        ) : detail.status === "in_review" && isWorkspaceAdmin ? (
          <div className="space-y-1.5 rounded-md border border-border bg-[#faf8f4] p-3">
            <Label htmlFor="pipeline-approve-note" className="text-xs">
              Approval note (optional)
            </Label>
            <Textarea
              id="pipeline-approve-note"
              rows={2}
              placeholder="Optional sign-off note for creator handoff..."
              value={approveNotes}
              onChange={(e) => setApproveNotes(e.target.value)}
            />
          </div>
        ) : null}

        <DialogFooter className="flex-wrap justify-between gap-2 border-t border-border pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <Button asChild type="button" variant="outline" size="sm">
              <Link href="/content">
                <Clapperboard className="h-3.5 w-3.5" aria-hidden="true" />
                Open in Content Studio
              </Link>
            </Button>
            {canArchive ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isBusy}
                isLoading={archiveMutation.isPending}
                onClick={() => archiveMutation.mutate()}
              >
                <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                Archive
              </Button>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {detail.status === "draft" ? (
              <Button
                type="button"
                size="sm"
                disabled={isBusy}
                isLoading={submitMutation.isPending}
                onClick={() => submitMutation.mutate()}
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                Submit for Review
              </Button>
            ) : null}

            {detail.status === "in_review" && isWorkspaceAdmin && !changesMode ? (
              <>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isBusy}
                  onClick={() => setChangesMode(true)}
                >
                  Request Changes
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={isBusy}
                  isLoading={approveMutation.isPending}
                  onClick={() => approveMutation.mutate()}
                >
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Approve
                </Button>
              </>
            ) : null}

            {detail.status === "approved" ? (
              <Button type="button" size="sm" onClick={() => onRequestHandoff(detail)}>
                <UserCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Assign Creator Deliverable
              </Button>
            ) : null}
          </div>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
