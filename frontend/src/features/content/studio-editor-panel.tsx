"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Archive,
  ArrowRight,
  BookOpen,
  Check,
  CheckCircle2,
  Clapperboard,
  Clock,
  Edit3,
  Eye,
  Film,
  History,
  MessageSquareWarning,
  Plus,
  Save,
  Send,
  Share2,
  Sparkles,
  Video,
  X,
} from "lucide-react";
import { toast } from "sonner";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { StatusBadge } from "@/components/common/status-badge";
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
import { Textarea } from "@/components/ui/textarea";
import {
  classifyKnowledgeProvenance,
  inferFormatBadgeLabel,
  parseConceptCards,
  parseHookCards,
  parseScriptProductionSheet,
  parseStructuredSections,
  STUDIO_TONES,
  VIDEO_PLATFORMS,
  type VideoStudioStageId,
} from "@/features/content/video-studio-utils";
import { ApiError, contentApi } from "@/lib/api/client";
import { formatDateTime, humanizeEnum } from "@/lib/utils/format";
import type {
  CampaignRead,
  ContentDetailRead,
  ContentRead,
  ContentRevisionRead,
} from "@/types/api";

interface StudioEditorPanelProps {
  workspaceId: string;
  isWorkspaceAdmin: boolean;
  selectedItem: ContentRead | null;
  campaigns: CampaignRead[];
  publishingConnectedCount: number;
  selectedAngle?: string;
  selectedHook?: string;
  onContentUpdated: (updated: ContentRead) => void;
  onCarryToNextStep?: (
    payload: { angle?: string; hook?: string },
    targetStage: VideoStudioStageId,
  ) => void;
}

type EditorTab = "preview" | "edit" | "revisions";

export function StudioEditorPanel({
  workspaceId,
  isWorkspaceAdmin,
  selectedItem,
  campaigns,
  publishingConnectedCount,
  selectedAngle,
  selectedHook,
  onContentUpdated,
  onCarryToNextStep,
}: StudioEditorPanelProps) {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = React.useState<EditorTab>("preview");
  const [draftBody, setDraftBody] = React.useState("");
  const [draftPlatform, setDraftPlatform] = React.useState("");
  const [draftTone, setDraftTone] = React.useState("");
  const [editNote, setEditNote] = React.useState("");
  const [requestChangesOpen, setRequestChangesOpen] = React.useState(false);
  const [changeFeedback, setChangeFeedback] = React.useState("");
  const [approveDialogOpen, setApproveDialogOpen] = React.useState(false);
  const [approveNotes, setApproveNotes] = React.useState("");
  const [publishDialogOpen, setPublishDialogOpen] = React.useState(false);
  const [publishFeedback, setPublishFeedback] = React.useState<string | null>(null);

  const detailQuery = useQuery({
    queryKey: ["content-detail", workspaceId, selectedItem?.id],
    queryFn: ({ signal }) => contentApi.getDetail(workspaceId, selectedItem!.id, signal),
    enabled: Boolean(workspaceId && selectedItem?.id),
  });

  const detail: ContentDetailRead | ContentRead | null = detailQuery.data ?? selectedItem;

  React.useEffect(() => {
    if (detail) {
      setDraftBody(detail.generated_body);
      setDraftPlatform(detail.platform);
      setDraftTone(detail.tone);
      setEditNote("");
      setPublishFeedback(null);
      setActiveTab((prev) => (prev === "revisions" ? "preview" : prev));
    }
  }, [detail?.id, detail?.generated_body, detail?.platform, detail?.tone]); // eslint-disable-line react-hooks/exhaustive-deps

  const invalidateContentQueries = async (contentId: string) => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["content-list", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["content-detail", workspaceId, contentId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard-content", workspaceId] }),
      queryClient.invalidateQueries({ queryKey: ["dashboard-content-queue", workspaceId] }),
    ]);
  };

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!detail) throw new Error("No content selected");
      return contentApi.update(workspaceId, detail.id, {
        generated_body: draftBody,
        platform: draftPlatform,
        tone: draftTone,
        edit_note: editNote.trim() || undefined,
      });
    },
    onSuccess: async (updated) => {
      toast.success(
        updated.status === "draft" && detail?.status !== "draft"
          ? "Saved changes and returned item to draft for fresh review."
          : "Draft saved with revision snapshot.",
      );
      onContentUpdated(updated);
      setEditNote("");
      setActiveTab("preview");
      await invalidateContentQueries(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Failed to save draft.");
    },
  });

  const submitReviewMutation = useMutation({
    mutationFn: async () => contentApi.submitReview(workspaceId, detail!.id),
    onSuccess: async (updated) => {
      toast.success("Submitted for editorial review.");
      onContentUpdated(updated);
      await invalidateContentQueries(updated.id);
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
      setApproveDialogOpen(false);
      setApproveNotes("");
      onContentUpdated(updated);
      await invalidateContentQueries(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to approve content.");
    },
  });

  const requestChangesMutation = useMutation({
    mutationFn: async () => contentApi.requestChanges(workspaceId, detail!.id, changeFeedback.trim()),
    onSuccess: async (updated) => {
      toast.success("Changes requested. Item returned to draft.");
      setRequestChangesOpen(false);
      setChangeFeedback("");
      onContentUpdated(updated);
      await invalidateContentQueries(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to request changes.");
    },
  });

  const archiveMutation = useMutation({
    mutationFn: async () => contentApi.archive(workspaceId, detail!.id),
    onSuccess: async (updated) => {
      toast.success("Content archived.");
      onContentUpdated(updated);
      await invalidateContentQueries(updated.id);
    },
    onError: (err) => {
      toast.error(err instanceof ApiError ? err.message : "Unable to archive content.");
    },
  });

  const publishMutation = useMutation({
    mutationFn: async (target: string) => contentApi.publish(workspaceId, detail!.id, target),
    onSuccess: async (updated) => {
      toast.success("Published successfully.");
      setPublishDialogOpen(false);
      onContentUpdated(updated);
      await invalidateContentQueries(updated.id);
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError
          ? err.message
          : "No verified social publishing channel is connected.";
      setPublishFeedback(msg);
    },
  });

  if (!detail) {
    return (
      <Card className="h-full">
        <CardContent className="flex min-h-[540px] flex-col items-center justify-center px-6 py-12 text-center">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-lg border border-border bg-[#f4f0e8] text-primary">
            <Clapperboard className="h-6 w-6" aria-hidden="true" />
          </div>
          <h3 className="font-editorial text-xl font-normal text-foreground">
            Production Sheet &amp; Editorial Canvas
          </h3>
          <p className="mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">
            Start with Step 01 on the left to generate concept angles, compare hooks, build
            structured 15–60s script production sheets and storyboards, or pick an existing draft
            from Studio Library.
          </p>
        </CardContent>
      </Card>
    );
  }

  const formatLabel = inferFormatBadgeLabel(detail.prompt_brief, detail.content_type);
  const linkedCampaign = campaigns.find((c) => c.id === detail.campaign_id);
  const conceptCards = parseConceptCards(detail.generated_body);
  const hookCards = conceptCards.length === 0 ? parseHookCards(detail.generated_body) : [];
  const productionSheet =
    conceptCards.length === 0 && hookCards.length === 0
      ? parseScriptProductionSheet(detail.generated_body)
      : null;
  const structuredSections = parseStructuredSections(detail.generated_body);
  const revisions: ContentRevisionRead[] = detailQuery.data?.revisions ?? [];
  const provenanceMode = classifyKnowledgeProvenance(detail.rag_sources);
  const isEditable = detail.status !== "published" && detail.status !== "archived";
  const hasUnsavedChanges =
    draftBody !== detail.generated_body ||
    draftPlatform !== detail.platform ||
    draftTone !== detail.tone;

  const isBusy =
    saveMutation.isPending ||
    submitReviewMutation.isPending ||
    approveMutation.isPending ||
    requestChangesMutation.isPending ||
    archiveMutation.isPending;

  const insertSceneTemplate = () => {
    const nextNum = (productionSheet?.scenes.length ?? 0) + 1;
    const block = `\n\n## Scene ${nextNum}: New Beat\n- **Timestamp:** 0:00 - 0:05\n- **Visual Direction:** Creator speaks directly to camera\n- **Spoken Dialogue:** \n- **On-Screen Text:** \n- **B-Roll Suggestions:** `;
    setDraftBody((prev) => `${prev.trimEnd()}${block}`);
  };

  return (
    <Card className="flex h-full flex-col">
      {/* Studio Document Header */}
      <CardHeader className="space-y-3 border-b border-border/80">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge variant="default" className="text-[11px]">
                <Film className="h-3 w-3" aria-hidden="true" />
                {formatLabel}
              </Badge>
              <Badge variant="neutral" className="text-[11px]">
                {humanizeEnum(detail.platform)}
              </Badge>
              <Badge variant="outline" className="text-[11px]">
                {humanizeEnum(detail.tone)}
              </Badge>
              <DataOriginBadge origin={detail.data_origin} />
            </div>
            <CardTitle className="font-editorial text-xl font-normal leading-snug">
              {linkedCampaign ? linkedCampaign.name : "Workspace Creative Draft"}
            </CardTitle>
            <CardDescription className="line-clamp-2">
              {detail.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "").slice(0, 220)}
            </CardDescription>
          </div>

          <div className="flex shrink-0 flex-row items-center gap-2 sm:flex-col sm:items-end">
            <StatusBadge status={detail.status} />
            <span className="text-[11px] text-muted-foreground tabular-nums">
              Updated {formatDateTime(detail.updated_at)}
            </span>
          </div>
        </div>

        {/* Canvas Mode Switcher */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <div className="flex w-full flex-wrap rounded-md border border-border bg-[#f4f0e8] p-0.5 sm:inline-flex sm:w-auto">
            <Button
              type="button"
              size="sm"
              variant={activeTab === "preview" ? "default" : "ghost"}
              onClick={() => setActiveTab("preview")}
              className="h-7 flex-1 px-2 text-xs sm:flex-none sm:px-2.5"
            >
              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
              Production Sheet
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "edit" ? "default" : "ghost"}
              disabled={!isEditable}
              onClick={() => setActiveTab("edit")}
              className="h-7 flex-1 px-2 text-xs sm:flex-none sm:px-2.5"
            >
              <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
              Edit Draft
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "revisions" ? "default" : "ghost"}
              onClick={() => setActiveTab("revisions")}
              className="h-7 flex-1 px-2 text-xs sm:flex-none sm:px-2.5"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              Revisions ({revisions.length})
            </Button>
          </div>

          {onCarryToNextStep && conceptCards.length === 0 && hookCards.length === 0 ? (
            <div className="flex flex-wrap items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-7 px-2.5 text-xs"
                onClick={() =>
                  onCarryToNextStep(
                    { hook: productionSheet?.hook || detail.generated_body.slice(0, 140) },
                    "storyboard",
                  )
                }
              >
                Next: Storyboard
                <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="h-7 px-2.5 text-xs"
                onClick={() =>
                  onCarryToNextStep(
                    { angle: productionSheet?.hook || detail.generated_body.slice(0, 140) },
                    "creator_brief",
                  )
                }
              >
                Creator Brief
                <ArrowRight className="h-3 w-3" aria-hidden="true" />
              </Button>
            </div>
          ) : null}
        </div>
      </CardHeader>

      <CardContent className="flex-1 space-y-5 pt-5">
        {/* Review Feedback Notice */}
        {detail.review_notes ? (
          <div className="flex items-start gap-2.5 rounded-md border border-[#ecd0ba] bg-[#fdf5ed] p-3 text-xs text-[#7c3912]">
            <MessageSquareWarning
              className="mt-0.5 h-4 w-4 shrink-0 text-[#9a4616]"
              aria-hidden="true"
            />
            <div>
              <p className="font-semibold">Editorial Note</p>
              <p className="mt-0.5 leading-relaxed">{detail.review_notes}</p>
            </div>
          </div>
        ) : null}

        {/* Transparent Brand Knowledge Provenance */}
        <div className="rounded-md border border-border bg-[#faf8f4] p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-foreground">
              <BookOpen className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              Brand Knowledge Provenance
            </span>
            {provenanceMode === "retrieved" ? (
              <Badge variant="success" className="text-[11px]">
                Brand-Grounded (Live Retrieval)
              </Badge>
            ) : provenanceMode === "historical" ? (
              <Badge variant="warning" className="text-[11px]">
                Historical Source References
              </Badge>
            ) : (
              <Badge variant="neutral" className="text-[11px]">
                Generated Without Brand Grounding
              </Badge>
            )}
          </div>

          {provenanceMode === "retrieved" ? (
            <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
              {detail.rag_sources.map((src, idx) => (
                <div
                  key={`${src.document_id}-${src.chunk_id ?? idx}`}
                  className="rounded border border-border bg-card p-2.5 text-xs"
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-medium text-foreground">{src.title}</p>
                    {src.score !== null && src.score !== undefined ? (
                      <Badge variant="default" className="shrink-0 px-1.5 py-0 text-[10px]">
                        {(src.score * 100).toFixed(0)}% match
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-0.5 text-[11px] text-muted-foreground">
                    {humanizeEnum(src.category)}
                    {src.page_number ? ` · Page ${src.page_number}` : ""}
                  </p>
                  {src.excerpt ? (
                    <p className="mt-1.5 line-clamp-2 border-l-2 border-primary/30 pl-2 text-[11px] leading-relaxed text-muted-foreground">
                      {src.excerpt}
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          ) : provenanceMode === "historical" ? (
            <div className="mt-2 space-y-2">
              <p className="text-xs text-muted-foreground">
                This saved record references workspace document metadata below, without retrieved
                vector chunk excerpts from live search.
              </p>
              <div className="flex flex-wrap gap-2">
                {detail.rag_sources.map((src, idx) => (
                  <div
                    key={`${src.document_id}-${idx}`}
                    className="rounded border border-border bg-card px-2.5 py-1.5 text-xs"
                  >
                    <span className="font-medium text-foreground">{src.title}</span>
                    <span className="ml-1.5 text-[11px] text-muted-foreground">
                      ({humanizeEnum(src.category)})
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="mt-1.5 text-xs text-muted-foreground">
              No Brand Knowledge chunks were retrieved during generation. Copy reflects your creative
              brief and campaign context only.
            </p>
          )}
        </div>

        {/* Main Canvas Views */}
        {activeTab === "preview" ? (
          <div className="space-y-4">
            {/* 1. Concept Comparison Cards */}
            {conceptCards.length > 0 ? (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-[11px] font-semibold tracking-[0.1em] text-muted-foreground uppercase">
                    Concept Comparison ({conceptCards.length} angles)
                  </p>
                  <span className="text-xs text-muted-foreground">
                    Select one concept to carry into Hook Comparison
                  </span>
                </div>
                <div className="grid gap-3.5 md:grid-cols-2 xl:grid-cols-3">
                  {conceptCards.map((card, idx) => {
                    const isSelected = selectedAngle === card.creativeAngle;
                    return (
                      <div
                        key={`${card.title}-${idx}`}
                        className={
                          isSelected
                            ? "flex flex-col justify-between rounded-lg border-2 border-primary bg-[#f3f8f4] p-4"
                            : "flex flex-col justify-between rounded-lg border border-border bg-card p-4"
                        }
                      >
                        <div className="space-y-3 text-xs">
                          <div className="flex items-start justify-between gap-2 border-b border-border/70 pb-2">
                            <h4 className="font-editorial text-base font-normal text-foreground">
                              {card.title}
                            </h4>
                            {isSelected ? (
                              <Badge variant="success" className="shrink-0 text-[10px]">
                                <Check className="h-3 w-3" aria-hidden="true" />
                                Selected
                              </Badge>
                            ) : null}
                          </div>

                          <div>
                            <p className="text-[10px] font-semibold tracking-wider text-primary uppercase">
                              Creative Angle
                            </p>
                            <p className="mt-0.5 leading-relaxed text-foreground">
                              {card.creativeAngle}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-semibold tracking-wider text-[#9a4616] uppercase">
                              Hook
                            </p>
                            <p className="mt-0.5 font-medium leading-relaxed text-foreground">
                              {card.hook}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                              Audience Appeal
                            </p>
                            <p className="mt-0.5 leading-relaxed text-muted-foreground">
                              {card.audienceAppeal}
                            </p>
                          </div>

                          <div>
                            <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                              Creative Rationale
                            </p>
                            <p className="mt-0.5 leading-relaxed text-muted-foreground">
                              {card.creativeRationale}
                            </p>
                          </div>
                        </div>

                        {onCarryToNextStep ? (
                          <Button
                            type="button"
                            size="sm"
                            variant={isSelected ? "default" : "outline"}
                            className="mt-4 w-full text-xs"
                            onClick={() =>
                              onCarryToNextStep(
                                {
                                  angle: card.creativeAngle,
                                  hook: card.hook !== "—" ? card.hook : undefined,
                                },
                                "hooks",
                              )
                            }
                          >
                            {isSelected ? "Selected · Build Hooks" : "Select Concept & Build Hooks"}
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : hookCards.length > 0 ? (
              /* 2. Hook Comparison Cards */
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <p className="text-[11px] font-semibold tracking-[0.1em] text-muted-foreground uppercase">
                    Hook Comparison ({hookCards.length} options)
                  </p>
                  <span className="text-xs text-muted-foreground">
                    Pick your strongest 0–3s opener to carry into Script
                  </span>
                </div>
                <div className="grid gap-3 md:grid-cols-2">
                  {hookCards.map((hook, idx) => {
                    const isSelected = selectedHook === hook.hookLine;
                    return (
                      <div
                        key={`${hook.title}-${idx}`}
                        className={
                          isSelected
                            ? "flex flex-col justify-between rounded-lg border-2 border-primary bg-[#f3f8f4] p-4"
                            : "flex flex-col justify-between rounded-lg border border-border bg-card p-4"
                        }
                      >
                        <div className="space-y-2.5 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-primary">{hook.title}</span>
                            {isSelected ? (
                              <Badge variant="success" className="text-[10px]">
                                Selected Hook
                              </Badge>
                            ) : null}
                          </div>
                          <p className="rounded bg-[#faf8f4] p-2.5 font-medium leading-relaxed text-foreground">
                            “{hook.hookLine}”
                          </p>
                          <div className="grid gap-2 sm:grid-cols-2">
                            <div>
                              <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                                Visual Action
                              </p>
                              <p className="mt-0.5 text-muted-foreground">{hook.visualAction}</p>
                            </div>
                            <div>
                              <p className="text-[10px] font-semibold tracking-wider text-[#9a4616] uppercase">
                                On-Screen Text
                              </p>
                              <p className="mt-0.5 font-medium text-[#7c3912]">
                                {hook.onScreenText}
                              </p>
                            </div>
                          </div>
                          {hook.whyItWorks !== "—" ? (
                            <p className="text-[11px] text-muted-foreground">
                              <strong className="text-foreground">Rationale:</strong>{" "}
                              {hook.whyItWorks}
                            </p>
                          ) : null}
                        </div>

                        {onCarryToNextStep ? (
                          <Button
                            type="button"
                            size="sm"
                            variant={isSelected ? "default" : "outline"}
                            className="mt-3 w-full text-xs"
                            onClick={() => onCarryToNextStep({ hook: hook.hookLine }, "script")}
                          >
                            Select Hook &amp; Write Script
                            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                          </Button>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : productionSheet ? (
              /* 3. Structured Video Script & Storyboard Production Sheet */
              <div className="space-y-4">
                {/* Top Hook Banner */}
                <div className="rounded-lg border border-[#ecd0ba] bg-[#fdf7f2] p-4">
                  <p className="text-[10px] font-semibold tracking-[0.12em] text-[#9a4616] uppercase">
                    Opening Hook (0–3s)
                  </p>
                  <p className="mt-1 font-editorial text-lg leading-snug text-foreground">
                    {productionSheet.hook}
                  </p>
                </div>

                {/* Scene-by-Scene Production Table / Cards */}
                <div className="space-y-3">
                  <p className="text-[11px] font-semibold tracking-[0.1em] text-muted-foreground uppercase">
                    Scene Production Breakdown ({productionSheet.scenes.length} scenes)
                  </p>

                  {productionSheet.scenes.map((scene) => (
                    <div
                      key={scene.sceneNumber}
                      className="rounded-lg border border-border bg-card p-4"
                    >
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-2.5">
                        <div className="flex items-center gap-2">
                          <span className="inline-flex h-6 items-center rounded bg-primary px-2 font-mono text-[11px] font-semibold text-primary-foreground">
                            Scene {scene.sceneNumber}
                          </span>
                          <span className="text-sm font-semibold text-foreground">
                            {scene.sceneTitle}
                          </span>
                        </div>
                        <Badge variant="outline" className="font-mono text-[11px]">
                          <Clock className="h-3 w-3" aria-hidden="true" />
                          {scene.timestamp}
                        </Badge>
                      </div>

                      <div className="grid gap-3 text-xs sm:grid-cols-2">
                        <div className="space-y-1 rounded bg-[#faf8f4] p-2.5">
                          <p className="text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                            Visual Direction
                          </p>
                          <p className="leading-relaxed text-foreground">{scene.visualDirection}</p>
                        </div>

                        <div className="space-y-1 rounded bg-[#faf8f4] p-2.5">
                          <p className="text-[10px] font-semibold tracking-wider text-primary uppercase">
                            Spoken Dialogue
                          </p>
                          <p className="leading-relaxed text-foreground">{scene.spokenDialogue}</p>
                        </div>

                        <div className="space-y-1 rounded border border-[#ecd0ba]/70 bg-[#fdf7f2] p-2.5">
                          <p className="text-[10px] font-semibold tracking-wider text-[#9a4616] uppercase">
                            On-Screen Text
                          </p>
                          <p className="font-medium leading-relaxed text-[#7c3912]">
                            {scene.onScreenText}
                          </p>
                        </div>

                        <div className="space-y-1 rounded border border-border/80 bg-card p-2.5">
                          <p className="inline-flex items-center gap-1 text-[10px] font-semibold tracking-wider text-muted-foreground uppercase">
                            <Video className="h-3 w-3" aria-hidden="true" />
                            B-Roll Suggestions
                          </p>
                          <p className="leading-relaxed text-foreground">
                            {scene.bRollSuggestions}
                          </p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>

                {/* Closing CTA Banner */}
                <div className="rounded-lg border border-[#c3d7c7] bg-[#f2f7f3] p-4">
                  <p className="text-[10px] font-semibold tracking-[0.12em] text-primary uppercase">
                    Closing Call-to-Action (CTA)
                  </p>
                  <p className="mt-1 text-sm font-medium leading-relaxed text-foreground">
                    {productionSheet.cta}
                  </p>
                </div>
              </div>
            ) : structuredSections.length > 1 ? (
              /* 4. Multi-Section Captions / Creator Brief Sheet */
              <div className="space-y-3">
                {structuredSections.map((sec, idx) => (
                  <div
                    key={`${sec.title}-${idx}`}
                    className="rounded-lg border border-border bg-card p-4"
                  >
                    <h4 className="mb-2 text-xs font-semibold tracking-wide text-primary uppercase">
                      {sec.title}
                    </h4>
                    <div className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                      {sec.body}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              /* 5. Clean Single-Draft Card (e.g. legacy ad/email copy) */
              <div className="rounded-lg border border-border bg-[#fcfaf6] p-4 whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                {detail.generated_body}
              </div>
            )}

            <p className="text-[11px] text-muted-foreground">
              Written production sheet and creative direction only. Filming, editing, and social
              channel publishing are performed outside this workspace unless an adapter is connected.
            </p>
          </div>
        ) : activeTab === "edit" ? (
          <div className="space-y-4">
            {detail.status === "in_review" || detail.status === "approved" ? (
              <div className="rounded-md border border-[#ecd0ba] bg-[#fdf5ed] p-3 text-xs text-[#7c3912]">
                Saving edits to an <strong>{humanizeEnum(detail.status)}</strong> item automatically
                returns it to <strong>Draft</strong> status so reviewers approve the latest version.
              </div>
            ) : null}

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="edit-platform">Target Platform</Label>
                <Select value={draftPlatform} onValueChange={setDraftPlatform}>
                  <SelectTrigger id="edit-platform">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {VIDEO_PLATFORMS.map((p) => (
                      <SelectItem key={p.value} value={p.value}>
                        {p.label}
                      </SelectItem>
                    ))}
                    {!VIDEO_PLATFORMS.some((p) => p.value === draftPlatform) && draftPlatform ? (
                      <SelectItem value={draftPlatform}>{humanizeEnum(draftPlatform)}</SelectItem>
                    ) : null}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="edit-tone">Tone</Label>
                <Select value={draftTone} onValueChange={setDraftTone}>
                  <SelectTrigger id="edit-tone">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {STUDIO_TONES.map((t) => (
                      <SelectItem key={t.value} value={t.value}>
                        {t.label}
                      </SelectItem>
                    ))}
                    {!STUDIO_TONES.some((t) => t.value === draftTone) && draftTone ? (
                      <SelectItem value={draftTone}>{humanizeEnum(draftTone)}</SelectItem>
                    ) : null}
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <Label htmlFor="edit-body">Production Script, Scenes &amp; Copy</Label>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-7 px-2 text-xs text-primary"
                  onClick={insertSceneTemplate}
                >
                  <Plus className="h-3 w-3" aria-hidden="true" />
                  Insert Scene Block
                </Button>
              </div>
              <Textarea
                id="edit-body"
                rows={15}
                value={draftBody}
                onChange={(e) => setDraftBody(e.target.value)}
                className="font-mono text-xs leading-relaxed"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="edit-note">Revision note (optional)</Label>
              <Input
                id="edit-note"
                placeholder="e.g., Tightened Scene 1 hook and updated closing CTA"
                value={editNote}
                onChange={(e) => setEditNote(e.target.value)}
              />
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setDraftBody(detail.generated_body);
                  setDraftPlatform(detail.platform);
                  setDraftTone(detail.tone);
                  setActiveTab("preview");
                }}
              >
                <X className="h-3.5 w-3.5" aria-hidden="true" />
                Cancel
              </Button>
              <Button
                type="button"
                size="sm"
                isLoading={saveMutation.isPending}
                disabled={draftBody.trim().length < 5 || !hasUnsavedChanges}
                onClick={() => saveMutation.mutate()}
              >
                <Save className="h-3.5 w-3.5" aria-hidden="true" />
                Save Changes
              </Button>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            {detailQuery.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : revisions.length === 0 ? (
              <p className="text-xs text-muted-foreground">No revisions recorded yet.</p>
            ) : (
              <div className="space-y-2.5">
                {revisions.map((rev, index) => (
                  <div key={rev.id} className="rounded-md border border-border bg-card p-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[11px] text-muted-foreground">
                          v{index + 1}
                        </span>
                        <StatusBadge status={rev.previous_status} />
                        <ArrowRight className="h-3 w-3 text-muted-foreground" aria-hidden="true" />
                        <StatusBadge status={rev.new_status} />
                      </div>
                      <span className="text-[11px] text-muted-foreground tabular-nums">
                        {formatDateTime(rev.created_at)}
                      </span>
                    </div>
                    {rev.note ? (
                      <p className="mt-1.5 font-medium text-foreground">{rev.note}</p>
                    ) : null}
                    <p className="mt-1.5 line-clamp-3 whitespace-pre-wrap text-[11px] text-muted-foreground">
                      {rev.body_snapshot}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </CardContent>

      {/* Editorial Workflow Action Footer */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-[#f8f5ee] px-5 py-3.5">
        <div className="text-xs text-muted-foreground">
          {detail.status === "draft" ? (
            <span>Ready to submit for editorial approval when edits are saved.</span>
          ) : detail.status === "in_review" ? (
            <span>
              {isWorkspaceAdmin
                ? "Editorial review required before production handoff."
                : "Submitted and awaiting Admin approval."}
            </span>
          ) : detail.status === "approved" ? (
            <span>
              Approved for creator handoff.{" "}
              {publishingConnectedCount === 0 ? "Direct social publishing not connected." : ""}
            </span>
          ) : (
            <span>Status: {humanizeEnum(detail.status)}.</span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isEditable && activeTab !== "edit" ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isBusy}
              onClick={() => setActiveTab("edit")}
            >
              <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
              Edit
            </Button>
          ) : null}

          {detail.status === "draft" ? (
            <>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isBusy}
                onClick={() => archiveMutation.mutate()}
              >
                <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                Archive
              </Button>
              <Button
                type="button"
                size="sm"
                isLoading={submitReviewMutation.isPending}
                disabled={isBusy || hasUnsavedChanges}
                onClick={() => submitReviewMutation.mutate()}
              >
                <Send className="h-3.5 w-3.5" aria-hidden="true" />
                Submit for Review
              </Button>
            </>
          ) : null}

          {detail.status === "in_review" && isWorkspaceAdmin ? (
            <>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isBusy}
                onClick={() => setRequestChangesOpen(true)}
              >
                Request Changes
              </Button>
              <Button
                type="button"
                size="sm"
                disabled={isBusy}
                onClick={() => setApproveDialogOpen(true)}
              >
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Approve
              </Button>
            </>
          ) : null}

          {detail.status === "approved" && isWorkspaceAdmin ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setPublishFeedback(null);
                setPublishDialogOpen(true);
              }}
            >
              <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
              Publishing Status
            </Button>
          ) : null}
        </div>
      </div>

      {/* Approve Modal */}
      <Dialog open={approveDialogOpen} onOpenChange={setApproveDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Approve Creative Content</DialogTitle>
            <DialogDescription>
              Mark this piece as approved for creator production handoff and record an audit note.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="approve-notes">Approval note (optional)</Label>
            <Textarea
              id="approve-notes"
              rows={3}
              placeholder="e.g., Approved for Q4 creator filming sprint."
              value={approveNotes}
              onChange={(e) => setApproveNotes(e.target.value)}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setApproveDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              isLoading={approveMutation.isPending}
              onClick={() => approveMutation.mutate()}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Confirm Approval
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Request Changes Modal */}
      <Dialog open={requestChangesOpen} onOpenChange={setRequestChangesOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Request Editorial Changes</DialogTitle>
            <DialogDescription>
              Return this draft to the creative team with specific revision notes.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2">
            <Label htmlFor="changes-notes">Required feedback</Label>
            <Textarea
              id="changes-notes"
              rows={3}
              placeholder="Describe what needs adjustment (hook, timestamps, dialogue, brand phrasing)..."
              value={changeFeedback}
              onChange={(e) => setChangeFeedback(e.target.value)}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setRequestChangesOpen(false)}>
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              disabled={changeFeedback.trim().length < 3}
              isLoading={requestChangesMutation.isPending}
              onClick={() => requestChangesMutation.mutate()}
            >
              Return to Draft
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Honest Social Publishing Modal */}
      <Dialog open={publishDialogOpen} onOpenChange={setPublishDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>External Channel Publishing</DialogTitle>
            <DialogDescription>
              Content is only marked published when a connected social channel confirms delivery.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div className="rounded-md border border-border bg-[#faf8f4] p-3 text-xs text-muted-foreground">
              {publishingConnectedCount === 0
                ? "No social publishing integrations (Instagram, TikTok, LinkedIn, YouTube) are currently connected in this workspace. Export or share the approved brief with your creator team manually."
                : "Select a connected publishing target below to attempt verified delivery."}
            </div>
            {publishFeedback ? (
              <div
                role="alert"
                className="flex items-start gap-2 rounded-md border border-[#e8c6c3] bg-[#fdf3f2] p-3 text-xs text-[#7f1d1d]"
              >
                <AlertCircle
                  className="mt-0.5 h-4 w-4 shrink-0 text-[#a32920]"
                  aria-hidden="true"
                />
                <span>{publishFeedback}</span>
              </div>
            ) : null}
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={() => setPublishDialogOpen(false)}>
              Close
            </Button>
            <Button
              type="button"
              isLoading={publishMutation.isPending}
              onClick={() => publishMutation.mutate(detail.platform)}
            >
              Check &amp; Attempt Publish
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}
