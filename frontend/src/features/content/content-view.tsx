"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  BookOpen,
  Check,
  CheckSquare,
  Clapperboard,
  Compass,
  FileText,
  Film,
  History,
  Plus,
  Sparkles,
  Users,
} from "lucide-react";
import { toast } from "sonner";

import { DataOriginBadge } from "@/components/common/data-origin-badge";
import { EmptyState } from "@/components/common/empty-state";
import { ErrorState } from "@/components/common/error-state";
import { PageHeader } from "@/components/common/page-header";
import { StatusBadge } from "@/components/common/status-badge";
import { StudioEditorPanel } from "@/features/content/studio-editor-panel";
import {
  buildVideoPromptBrief,
  classifyKnowledgeProvenance,
  inferFormatBadgeLabel,
  inferStageFromPromptBrief,
  SAMPLE_VIDEO_BRIEFS,
  STUDIO_TONES,
  VIDEO_PLATFORMS,
  VIDEO_STUDIO_STAGES,
  WORKFLOW_STEPPER_ITEMS,
  type ScriptDuration,
  type VideoStudioStageId,
  type WorkflowStepId,
} from "@/features/content/video-studio-utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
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
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import {
  ApiError,
  campaignsApi,
  contentApi,
  creatorsApi,
  knowledgeApi,
  systemApi,
} from "@/lib/api/client";
import { formatDate, formatDateTime, humanizeEnum } from "@/lib/utils/format";
import { useAuth } from "@/providers/auth-provider";
import type {
  CampaignCreatorRead,
  ContentRead,
  ContentStatus,
  ContentType,
  KnowledgeCategory,
} from "@/types/api";

interface DeliverableRow extends CampaignCreatorRead {
  campaignName: string;
}

const KNOWLEDGE_CATEGORIES: Array<{ value: KnowledgeCategory | "all"; label: string }> = [
  { value: "all", label: "All brand knowledge" },
  { value: "brand_guidelines", label: "Brand guidelines" },
  { value: "product_docs", label: "Product messaging" },
  { value: "campaign_brief", label: "Campaign briefs" },
  { value: "audience_persona", label: "Audience personas" },
  { value: "competitor_intel", label: "Competitor intel" },
];

export function ContentView() {
  const queryClient = useQueryClient();
  const { activeWorkspace, session } = useAuth();
  const workspaceId = activeWorkspace?.id ?? "";
  const isWorkspaceAdmin =
    activeWorkspace?.member_role === "admin" || session?.user.role === "admin";

  // Studio workspace tabs & library filters
  const [studioTab, setStudioTab] = React.useState<"studio" | "library">("studio");
  const [librarySubTab, setLibrarySubTab] = React.useState<"content" | "tasks" | "deliverables">(
    "content",
  );
  const [statusFilter, setStatusFilter] = React.useState<string>("all");
  const [campaignFilter, setCampaignFilter] = React.useState<string>("all");
  const [contentTypeFilter, setContentTypeFilter] = React.useState<string>("all");
  const [deliverableCampaignFilter, setDeliverableCampaignFilter] = React.useState<string>("all");
  const [deliverableCreatorFilter, setDeliverableCreatorFilter] = React.useState<string>("all");
  const [searchQuery, setSearchQuery] = React.useState("");

  // Revision modal state for Studio Library
  const [revisionModalItem, setRevisionModalItem] = React.useState<ContentRead | null>(null);

  // Creative brief & generation controls
  const [stage, setStage] = React.useState<VideoStudioStageId>("concepts");
  const [completedStages, setCompletedStages] = React.useState<WorkflowStepId[]>(["brief"]);
  const [duration, setDuration] = React.useState<ScriptDuration>("30s");
  const [platform, setPlatform] = React.useState<string>("tiktok");
  const [tone, setTone] = React.useState<string>("conversational");
  const [campaignId, setCampaignId] = React.useState<string>("none");
  const [creativeBrief, setCreativeBrief] = React.useState<string>(SAMPLE_VIDEO_BRIEFS[0]!.brief);
  const [selectedAngle, setSelectedAngle] = React.useState<string>("");
  const [selectedHook, setSelectedHook] = React.useState<string>("");
  const [useBrandKnowledge, setUseBrandKnowledge] = React.useState<boolean>(false);
  const [knowledgeCategory, setKnowledgeCategory] = React.useState<KnowledgeCategory | "all">("all");
  const [generateError, setGenerateError] = React.useState<{
    message: string;
    setupHint?: string | null;
  } | null>(null);

  const [selectedContent, setSelectedContent] = React.useState<ContentRead | null>(null);

  // Queries
  const contentQuery = useQuery({
    queryKey: [
      "content-list",
      workspaceId,
      statusFilter,
      campaignFilter,
      contentTypeFilter,
      searchQuery,
    ],
    queryFn: ({ signal }) =>
      contentApi.list(
        workspaceId,
        {
          status: statusFilter === "all" ? undefined : (statusFilter as ContentStatus),
          campaign_id: campaignFilter === "all" ? undefined : campaignFilter,
          content_type:
            contentTypeFilter === "all" ? undefined : (contentTypeFilter as ContentType),
          search: searchQuery.trim() || undefined,
          page: 1,
          page_size: 40,
        },
        signal,
      ),
    enabled: Boolean(workspaceId),
  });

  const campaignsQuery = useQuery({
    queryKey: ["studio-campaigns", workspaceId],
    queryFn: ({ signal }) => campaignsApi.list(workspaceId, { page: 1, page_size: 25 }, signal),
    enabled: Boolean(workspaceId),
  });

  const creatorsQuery = useQuery({
    queryKey: ["studio-creators", workspaceId],
    queryFn: ({ signal }) => creatorsApi.list(workspaceId, { page: 1, page_size: 50 }, signal),
    enabled: Boolean(workspaceId),
  });

  const knowledgeDocsQuery = useQuery({
    queryKey: ["studio-knowledge-docs", workspaceId],
    queryFn: ({ signal }) =>
      knowledgeApi.listDocuments(workspaceId, { page: 1, page_size: 25 }, signal),
    enabled: Boolean(workspaceId),
  });

  const tasksQuery = useQuery({
    queryKey: ["content-tasks", workspaceId],
    queryFn: ({ signal }) => contentApi.listTasks(workspaceId, { page: 1, page_size: 25 }, signal),
    enabled: Boolean(workspaceId),
  });

  const deliverablesQuery = useQuery({
    queryKey: ["studio-creator-deliverables", workspaceId, campaignsQuery.data?.items.length ?? 0],
    queryFn: async ({ signal }) => {
      const camps = campaignsQuery.data?.items ?? [];
      if (camps.length === 0) return [] as DeliverableRow[];
      const details = await Promise.all(
        camps.slice(0, 8).map((c) => campaignsApi.getDetail(workspaceId, c.id, signal)),
      );
      const rows: DeliverableRow[] = [];
      for (const camp of details) {
        for (const a of camp.creator_assignments) {
          rows.push({ ...a, campaignName: camp.name });
        }
      }
      return rows;
    },
    enabled: Boolean(workspaceId) && campaignsQuery.isSuccess,
  });

  const revisionModalQuery = useQuery({
    queryKey: ["library-revisions", workspaceId, revisionModalItem?.id],
    queryFn: ({ signal }) =>
      contentApi.listRevisions(workspaceId, revisionModalItem!.id, signal),
    enabled: Boolean(workspaceId && revisionModalItem?.id),
  });

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const items = React.useMemo(() => contentQuery.data?.items ?? [], [contentQuery.data?.items]);
  const campaigns = React.useMemo(
    () => campaignsQuery.data?.items ?? [],
    [campaignsQuery.data?.items],
  );
  const creators = React.useMemo(
    () => creatorsQuery.data?.items ?? [],
    [creatorsQuery.data?.items],
  );
  const campaignNameMap = React.useMemo(
    () => new Map(campaigns.map((c) => [c.id, c.name])),
    [campaigns],
  );
  const knowledgeDocs = React.useMemo(
    () => knowledgeDocsQuery.data?.items ?? [],
    [knowledgeDocsQuery.data?.items],
  );
  const indexedDocsCount = React.useMemo(
    () => knowledgeDocs.filter((d) => d.status === "indexed").length,
    [knowledgeDocs],
  );

  // Only allow live RAG grounding toggle when indexed docs exist
  React.useEffect(() => {
    setUseBrandKnowledge(indexedDocsCount > 0);
  }, [indexedDocsCount]);

  // Select initial item smoothly when list loads
  React.useEffect(() => {
    if (!selectedContent && items.length > 0) {
      setSelectedContent(items[0] ?? null);
    }
  }, [items, selectedContent]);

  const tasks = tasksQuery.data?.items ?? [];
  const allDeliverables = React.useMemo(
    () => deliverablesQuery.data ?? [],
    [deliverablesQuery.data],
  );

  const filteredDeliverables = React.useMemo(() => {
    return allDeliverables.filter((d) => {
      if (deliverableCampaignFilter !== "all" && d.campaign_id !== deliverableCampaignFilter) {
        return false;
      }
      if (deliverableCreatorFilter !== "all" && d.creator_id !== deliverableCreatorFilter) {
        return false;
      }
      return true;
    });
  }, [allDeliverables, deliverableCampaignFilter, deliverableCreatorFilter]);

  const publishingConnectedCount = React.useMemo(() => {
    if (!capabilitiesQuery.data) return 0;
    return Object.values(capabilitiesQuery.data.external_publishing).filter((c) => c.connected)
      .length;
  }, [capabilitiesQuery.data]);

  const groqReady =
    capabilitiesQuery.data?.integrations.groq?.status === "configured" ||
    capabilitiesQuery.data?.integrations.groq?.status === "connected";

  const activeStageMeta =
    VIDEO_STUDIO_STAGES.find((s) => s.id === stage) ?? VIDEO_STUDIO_STAGES[0]!;

  const markStageCompleted = React.useCallback((step: WorkflowStepId) => {
    setCompletedStages((prev) => (prev.includes(step) ? prev : [...prev, step]));
  }, []);

  const generateMutation = useMutation({
    mutationFn: async () => {
      const promptBrief = buildVideoPromptBrief({
        stage,
        duration,
        platform,
        creativeBrief,
        selectedAngle,
        selectedHook,
      });
      return contentApi.generate(workspaceId, {
        content_type: activeStageMeta.backendContentType,
        platform,
        tone,
        prompt_brief: promptBrief,
        campaign_id: campaignId === "none" ? null : campaignId,
        use_brand_knowledge: indexedDocsCount > 0 ? useBrandKnowledge : false,
        knowledge_category:
          indexedDocsCount > 0 && useBrandKnowledge && knowledgeCategory !== "all"
            ? knowledgeCategory
            : null,
        top_k: 4,
      });
    },
    onMutate: () => {
      setGenerateError(null);
    },
    onSuccess: async (created) => {
      toast.success(`${activeStageMeta.label} generated and saved as draft.`);
      markStageCompleted("brief");
      markStageCompleted(stage);
      setSelectedContent(created);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["content-list", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-content", workspaceId] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard-content-queue", workspaceId] }),
      ]);
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        setGenerateError({ message: err.message, setupHint: err.setupHint });
      } else {
        setGenerateError({
          message: "Unable to generate draft right now. Please try again shortly.",
        });
      }
    },
  });

  const handleApplySampleBrief = (presetId: string) => {
    const preset = SAMPLE_VIDEO_BRIEFS.find((p) => p.id === presetId);
    if (!preset) return;
    setStage(preset.stage);
    setDuration(preset.duration);
    setPlatform(preset.platform);
    setTone(preset.tone);
    setCreativeBrief(preset.brief);
    markStageCompleted("brief");
    setGenerateError(null);
  };

  const handleNewBrief = () => {
    setStudioTab("studio");
    setStage("concepts");
    setCompletedStages([]);
    setCreativeBrief("");
    setSelectedAngle("");
    setSelectedHook("");
    setGenerateError(null);
  };

  // Determine current active workflow step (highlights stage 08 when reviewing an in_review/approved item)
  const activeWorkflowStep: WorkflowStepId =
    selectedContent &&
    (selectedContent.status === "in_review" || selectedContent.status === "approved") &&
    inferStageFromPromptBrief(selectedContent.prompt_brief) === null
      ? "approval"
      : stage;

  const isApprovalDone =
    selectedContent?.status === "in_review" ||
    selectedContent?.status === "approved" ||
    selectedContent?.status === "published" ||
    completedStages.includes("approval");

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Organic Video Production Studio"
        title="Content Studio"
        description="Ideate creative concepts, compare hooks, build structured video production sheets, and manage editorial approval."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={groqReady ? "default" : "warning"} className="px-2.5 py-1 text-xs">
              <Sparkles className="h-3 w-3" aria-hidden="true" />
              {groqReady ? "AI Studio Ready" : "AI Drafting Needs Setup"}
            </Badge>
            <Badge
              variant={indexedDocsCount > 0 ? "success" : "neutral"}
              className="px-2.5 py-1 text-xs"
            >
              <BookOpen className="h-3 w-3" aria-hidden="true" />
              {indexedDocsCount} of {knowledgeDocs.length} brand docs indexed
            </Badge>
            <Button type="button" size="sm" onClick={handleNewBrief}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              New Creative Brief
            </Button>
          </div>
        }
      />

      <Tabs
        value={studioTab}
        onValueChange={(v) => setStudioTab(v === "library" ? "library" : "studio")}
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <TabsList>
            <TabsTrigger value="studio">
              <Clapperboard className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Video Studio Workbench
            </TabsTrigger>
            <TabsTrigger value="library">
              <FileText className="mr-1.5 h-3.5 w-3.5" aria-hidden="true" />
              Studio Library ({items.length})
            </TabsTrigger>
          </TabsList>

          {items.length > 0 && studioTab === "studio" ? (
            <div className="flex items-center gap-2">
              <span className="hidden text-xs text-muted-foreground sm:inline">Active draft:</span>
              <Select
                value={selectedContent?.id ?? ""}
                onValueChange={(id) => {
                  const found = items.find((i) => i.id === id);
                  if (found) {
                    setSelectedContent(found);
                    const inferred = inferStageFromPromptBrief(found.prompt_brief);
                    if (inferred) setStage(inferred);
                  }
                }}
              >
                <SelectTrigger className="w-full sm:w-72" aria-label="Select existing studio draft">
                  <SelectValue placeholder="Choose a workspace draft" />
                </SelectTrigger>
                <SelectContent>
                  {items.map((item) => (
                    <SelectItem key={item.id} value={item.id}>
                      {inferFormatBadgeLabel(item.prompt_brief, item.content_type)} ·{" "}
                      {humanizeEnum(item.platform)} ({humanizeEnum(item.status)})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          ) : null}
        </div>

        {/* TAB 1: SPLIT-PANE ORGANIC VIDEO STUDIO WORKBENCH */}
        <TabsContent value="studio" className="mt-5 space-y-5">
          {/* 8-Step Creative Workflow Progress Stepper + Guidance */}
          <Card className="bg-[#f7f4ec]/80">
            <CardContent className="space-y-3 px-4 py-3.5 sm:px-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.12em] text-muted-foreground uppercase">
                  <Compass className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                  Production Workflow Progress
                </span>
                <span className="text-xs font-medium text-foreground">
                  {activeStageMeta.stepNumber}. {activeStageMeta.label}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-4 lg:grid-cols-8">
                {WORKFLOW_STEPPER_ITEMS.map((step) => {
                  const isCurrent =
                    step.id === activeWorkflowStep ||
                    (step.stageId !== undefined && step.stageId === stage);
                  const isDone =
                    step.id === "brief"
                      ? creativeBrief.trim().length >= 5
                      : step.id === "approval"
                        ? isApprovalDone
                        : completedStages.includes(step.id);

                  return (
                    <button
                      key={step.id}
                      type="button"
                      disabled={!step.stageId}
                      onClick={() => {
                        if (step.stageId) setStage(step.stageId);
                      }}
                      className={
                        isCurrent
                          ? "flex items-center gap-1.5 rounded-md border border-primary bg-primary px-2.5 py-2 text-left text-primary-foreground shadow-2xs transition-colors cursor-pointer"
                          : isDone
                            ? "flex items-center gap-1.5 rounded-md border border-[#b9d1be] bg-[#ebf3ec] px-2.5 py-2 text-left text-[#163628] transition-colors hover:bg-[#e1ede3] cursor-pointer"
                            : "flex items-center gap-1.5 rounded-md border border-border bg-card px-2.5 py-2 text-left text-muted-foreground transition-colors hover:bg-[#faf8f4] disabled:cursor-default disabled:opacity-75"
                      }
                    >
                      <span
                        className={
                          isCurrent
                            ? "flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#faf8f4]/20 font-mono text-[10px] font-semibold"
                            : isDone
                              ? "flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground"
                              : "flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-[#efeae0] font-mono text-[10px]"
                        }
                      >
                        {isDone && !isCurrent ? (
                          <Check className="h-2.5 w-2.5" aria-hidden="true" />
                        ) : (
                          step.stepNumber
                        )}
                      </span>
                      <span className="truncate text-xs font-medium">{step.label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="flex flex-col gap-1 border-t border-border/70 pt-2.5 text-xs sm:flex-row sm:items-center sm:justify-between">
                <p className="text-muted-foreground">
                  <strong className="font-semibold text-foreground">Next step:</strong>{" "}
                  {activeStageMeta.guidance}
                </p>
                {selectedAngle || selectedHook ? (
                  <div className="flex flex-wrap items-center gap-2 text-[11px]">
                    {selectedAngle ? (
                      <Badge variant="default" className="max-w-[220px] truncate">
                        Angle: {selectedAngle}
                      </Badge>
                    ) : null}
                    {selectedHook ? (
                      <Badge variant="warning" className="max-w-[220px] truncate">
                        Hook: {selectedHook}
                      </Badge>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-12">
            {/* Left 5 cols: Creative Brief & Stage Composer */}
            <div className="min-w-0 space-y-5 lg:col-span-5">
              <Card>
                <CardHeader className="border-b border-border/70">
                  <CardTitle className="font-editorial text-lg font-normal">
                    01. Creative Brief &amp; Deliverable Mode
                  </CardTitle>
                  <CardDescription>
                    Select a creative stage, platform, and campaign brief.
                  </CardDescription>
                  <div className="flex flex-wrap gap-1.5 pt-2">
                    {SAMPLE_VIDEO_BRIEFS.map((preset) => (
                      <button
                        key={preset.id}
                        type="button"
                        onClick={() => handleApplySampleBrief(preset.id)}
                        className="rounded-md border border-border bg-[#faf8f4] px-2.5 py-1 text-[11px] font-medium text-foreground transition-colors hover:bg-[#efeae0] cursor-pointer"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>
                </CardHeader>

                <CardContent className="space-y-4 pt-4">
                  {/* Stage Selector */}
                  <div className="space-y-2">
                    <Label>Active Production Stage</Label>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                      {VIDEO_STUDIO_STAGES.map((item) => {
                        const active = stage === item.id;
                        const completed = completedStages.includes(item.id);
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => setStage(item.id)}
                            className={
                              active
                                ? "rounded-md border-2 border-primary bg-[#ebf3ec] px-2.5 py-2 text-left transition-colors cursor-pointer"
                                : "rounded-md border border-border bg-card px-2.5 py-2 text-left transition-colors hover:bg-[#faf8f4] cursor-pointer"
                            }
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-mono text-[10px] text-muted-foreground">
                                {item.stepNumber}
                              </span>
                              {completed ? (
                                <Check className="h-3 w-3 text-primary" aria-hidden="true" />
                              ) : null}
                            </div>
                            <span
                              className={
                                active
                                  ? "text-xs font-semibold text-primary"
                                  : "text-xs font-medium text-foreground"
                              }
                            >
                              {item.shortLabel}
                            </span>
                          </button>
                        );
                      })}
                    </div>
                    <p className="text-xs text-muted-foreground">{activeStageMeta.description}</p>
                  </div>

                  {/* Script Duration */}
                  {stage === "script" || stage === "storyboard" ? (
                    <div className="space-y-1.5">
                      <Label>Target Video Duration</Label>
                      <div className="grid grid-cols-3 gap-2">
                        {(["15s", "30s", "60s"] as const).map((len) => (
                          <Button
                            key={len}
                            type="button"
                            size="sm"
                            variant={duration === len ? "default" : "outline"}
                            onClick={() => setDuration(len)}
                          >
                            {len} Cut
                          </Button>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  {/* Platform & Tone */}
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="studio-platform">Platform</Label>
                      <Select value={platform} onValueChange={setPlatform}>
                        <SelectTrigger id="studio-platform">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {VIDEO_PLATFORMS.map((p) => (
                            <SelectItem key={p.value} value={p.value}>
                              {p.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>

                    <div className="space-y-1.5">
                      <Label htmlFor="studio-tone">Creative Tone</Label>
                      <Select value={tone} onValueChange={setTone}>
                        <SelectTrigger id="studio-tone">
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          {STUDIO_TONES.map((t) => (
                            <SelectItem key={t.value} value={t.value}>
                              {t.label}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    </div>
                  </div>

                  {/* Linked Campaign */}
                  <div className="space-y-1.5">
                    <Label htmlFor="studio-campaign">Campaign Context (optional)</Label>
                    <Select value={campaignId} onValueChange={setCampaignId}>
                      <SelectTrigger id="studio-campaign">
                        <SelectValue placeholder="Standalone studio piece" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="none">Standalone studio piece</SelectItem>
                        {campaigns.map((camp) => (
                          <SelectItem key={camp.id} value={camp.id}>
                            {camp.name}
                          </SelectItem>
                        ))}
                      </SelectContent>
                    </Select>
                  </div>

                  {/* Creative Brief Textarea */}
                  <div className="space-y-1.5">
                    <Label htmlFor="studio-brief">Creative Brief &amp; Key Outcome</Label>
                    <Textarea
                      id="studio-brief"
                      rows={4}
                      placeholder="Describe the target viewer, core tension, product moment to feature, and desired organic call-to-action..."
                      value={creativeBrief}
                      onChange={(e) => setCreativeBrief(e.target.value)}
                    />
                  </div>

                  {/* Carried Angle & Hook Fields */}
                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <Label htmlFor="studio-angle">Selected Angle</Label>
                      <Input
                        id="studio-angle"
                        placeholder="Pick from Concepts or enter angle"
                        value={selectedAngle}
                        onChange={(e) => setSelectedAngle(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="studio-hook">Selected Opening Hook</Label>
                      <Input
                        id="studio-hook"
                        placeholder="Pick from Hooks or enter opener"
                        value={selectedHook}
                        onChange={(e) => setSelectedHook(e.target.value)}
                      />
                    </div>
                  </div>

                  {/* Honest Brand Knowledge Grounding Availability */}
                  <div className="space-y-2.5 rounded-md border border-border bg-[#f7f4ec] p-3">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-semibold text-foreground">
                        Brand Knowledge for New Generation
                      </span>
                      <Badge variant={indexedDocsCount > 0 ? "success" : "neutral"}>
                        {indexedDocsCount} indexed / {knowledgeDocs.length} total
                      </Badge>
                    </div>

                    {indexedDocsCount > 0 ? (
                      <>
                        <label className="flex cursor-pointer items-start gap-2.5 text-xs">
                          <input
                            type="checkbox"
                            className="mt-0.5 h-4 w-4 accent-[#1b4332]"
                            checked={useBrandKnowledge}
                            onChange={(e) => setUseBrandKnowledge(e.target.checked)}
                          />
                          <span className="text-muted-foreground">
                            {useBrandKnowledge
                              ? "Live brand document retrieval enabled for this draft."
                              : "Disabled — this draft will generate from your brief only (ungrounded)."}
                          </span>
                        </label>
                        {useBrandKnowledge ? (
                          <Select
                            value={knowledgeCategory}
                            onValueChange={(v) =>
                              setKnowledgeCategory(v as KnowledgeCategory | "all")
                            }
                          >
                            <SelectTrigger className="h-8 text-xs" aria-label="Brand knowledge filter">
                              <SelectValue />
                            </SelectTrigger>
                            <SelectContent>
                              {KNOWLEDGE_CATEGORIES.map((cat) => (
                                <SelectItem key={cat.value} value={cat.value}>
                                  {cat.label}
                                </SelectItem>
                              ))}
                            </SelectContent>
                          </Select>
                        ) : null}
                      </>
                    ) : (
                      <p className="text-xs leading-relaxed text-muted-foreground">
                        0 documents are vector-indexed right now. New drafts will be generated{" "}
                        <strong>without brand grounding</strong> from your brief only (historical
                        saved drafts may still show prior document links).
                      </p>
                    )}
                  </div>

                  {generateError ? (
                    <ErrorState
                      title="Unable to generate creative draft"
                      message={generateError.message}
                      setupHint={generateError.setupHint}
                    />
                  ) : null}

                  <Button
                    type="button"
                    size="lg"
                    className="w-full"
                    disabled={creativeBrief.trim().length < 5}
                    isLoading={generateMutation.isPending}
                    onClick={() => generateMutation.mutate()}
                  >
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                    Generate {activeStageMeta.shortLabel}
                    {stage === "script" || stage === "storyboard" ? ` (${duration})` : ""}
                  </Button>
                </CardContent>
              </Card>
            </div>

            {/* Right 7 cols: Production Sheet, Concept Cards & Approval */}
            <div className="min-w-0 lg:col-span-7">
              <StudioEditorPanel
                workspaceId={workspaceId}
                isWorkspaceAdmin={isWorkspaceAdmin}
                selectedItem={selectedContent}
                campaigns={campaigns}
                publishingConnectedCount={publishingConnectedCount}
                selectedAngle={selectedAngle}
                selectedHook={selectedHook}
                onContentUpdated={(updated) => {
                  setSelectedContent(updated);
                  if (updated.status === "in_review" || updated.status === "approved") {
                    markStageCompleted("approval");
                  }
                }}
                onCarryToNextStep={(payload, targetStage) => {
                  markStageCompleted(stage);
                  if (payload.angle) setSelectedAngle(payload.angle);
                  if (payload.hook) setSelectedHook(payload.hook);
                  setStage(targetStage);
                  const nextMeta = VIDEO_STUDIO_STAGES.find((s) => s.id === targetStage);
                  toast.success(`Carried selection into ${nextMeta?.label ?? targetStage}.`);
                }}
              />
            </div>
          </div>
        </TabsContent>

        {/* TAB 2: STUDIO LIBRARY WITH REAL FILTERS & REVISIONS */}
        <TabsContent value="library" className="mt-5 space-y-4">
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div className="inline-flex flex-wrap gap-1 rounded-md border border-border bg-[#f4f0e8] p-0.5 self-start">
              <Button
                type="button"
                size="sm"
                variant={librarySubTab === "content" ? "default" : "ghost"}
                onClick={() => setLibrarySubTab("content")}
                className="h-8 px-3 text-xs"
              >
                <Film className="h-3.5 w-3.5" aria-hidden="true" />
                Drafts, Scripts &amp; Briefs ({items.length})
              </Button>
              <Button
                type="button"
                size="sm"
                variant={librarySubTab === "deliverables" ? "default" : "ghost"}
                onClick={() => setLibrarySubTab("deliverables")}
                className="h-8 px-3 text-xs"
              >
                <Users className="h-3.5 w-3.5" aria-hidden="true" />
                Creator Deliverables ({filteredDeliverables.length})
              </Button>
              <Button
                type="button"
                size="sm"
                variant={librarySubTab === "tasks" ? "default" : "ghost"}
                onClick={() => setLibrarySubTab("tasks")}
                className="h-8 px-3 text-xs"
              >
                <CheckSquare className="h-3.5 w-3.5" aria-hidden="true" />
                Creative Tasks ({tasks.length})
              </Button>
            </div>

            {librarySubTab === "content" ? (
              <div className="grid gap-2 sm:grid-cols-2 lg:flex lg:flex-wrap lg:items-center">
                <Input
                  placeholder="Search briefs or scripts..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="h-9 lg:w-44"
                />
                <Select value={campaignFilter} onValueChange={setCampaignFilter}>
                  <SelectTrigger className="lg:w-44" aria-label="Filter by campaign">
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
                <Select value={contentTypeFilter} onValueChange={setContentTypeFilter}>
                  <SelectTrigger className="lg:w-40" aria-label="Filter by content format">
                    <SelectValue placeholder="All formats" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All formats</SelectItem>
                    <SelectItem value="creator_brief">Creator Brief / Script</SelectItem>
                    <SelectItem value="ad_copy">Hook / Ad Copy</SelectItem>
                    <SelectItem value="social_post">Captions / Social</SelectItem>
                    <SelectItem value="email_sequence">Email Sequence</SelectItem>
                    <SelectItem value="landing_hero">Landing Hero</SelectItem>
                  </SelectContent>
                </Select>
                <Select value={statusFilter} onValueChange={setStatusFilter}>
                  <SelectTrigger className="lg:w-36" aria-label="Filter review status">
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
              </div>
            ) : librarySubTab === "deliverables" ? (
              <div className="grid gap-2 sm:grid-cols-2 lg:flex lg:items-center">
                <Select
                  value={deliverableCampaignFilter}
                  onValueChange={setDeliverableCampaignFilter}
                >
                  <SelectTrigger className="lg:w-48" aria-label="Filter deliverables by campaign">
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
                <Select
                  value={deliverableCreatorFilter}
                  onValueChange={setDeliverableCreatorFilter}
                >
                  <SelectTrigger className="lg:w-48" aria-label="Filter deliverables by creator">
                    <SelectValue placeholder="All creators" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="all">All creators</SelectItem>
                    {creators.map((creator) => (
                      <SelectItem key={creator.id} value={creator.id}>
                        {creator.name} ({creator.handle})
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            ) : null}
          </div>

          {librarySubTab === "content" ? (
            <Card className="min-w-0">
              <CardContent className="p-0">
                {contentQuery.isLoading ? (
                  <div className="space-y-3 p-6">
                    <Skeleton className="h-10 w-full" />
                    <Skeleton className="h-10 w-full" />
                  </div>
                ) : items.length === 0 ? (
                  <div className="p-6">
                    <EmptyState
                      icon={Clapperboard}
                      title="No scripts or briefs match these filters"
                      description="Create a new brief in Video Studio Workbench or clear filters."
                      action={
                        <Button type="button" size="sm" onClick={() => setStudioTab("studio")}>
                          Open Video Studio
                        </Button>
                      }
                    />
                  </div>
                ) : (
                  <>
                    {/* Mobile Cards */}
                    <div className="divide-y divide-border p-4 sm:hidden">
                      {items.map((item) => {
                        const campName = item.campaign_id
                          ? campaignNameMap.get(item.campaign_id) ?? "Campaign"
                          : "Standalone";
                        const prov = classifyKnowledgeProvenance(item.rag_sources);
                        return (
                          <div
                            key={item.id}
                            className="space-y-2.5 py-3.5 first:pt-0 last:pb-0"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <button
                                type="button"
                                onClick={() => {
                                  setSelectedContent(item);
                                  setStudioTab("studio");
                                }}
                                className="text-left text-sm font-semibold text-foreground hover:text-primary cursor-pointer"
                              >
                                {inferFormatBadgeLabel(item.prompt_brief, item.content_type)}
                              </button>
                              <StatusBadge status={item.status} />
                            </div>
                            <p className="text-xs font-medium text-muted-foreground">{campName}</p>
                            <p className="line-clamp-2 text-xs text-muted-foreground">
                              {item.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "")}
                            </p>
                            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                                <Badge variant="neutral" className="text-[10px]">
                                  {humanizeEnum(item.platform)}
                                </Badge>
                                <Badge variant="outline" className="text-[10px]">
                                  {prov === "retrieved"
                                    ? "Brand grounded"
                                    : prov === "historical"
                                      ? "Historical refs"
                                      : "Brief only"}
                                </Badge>
                                <DataOriginBadge origin={item.data_origin} />
                              </div>
                              <div className="flex items-center gap-1.5">
                                <Button
                                  type="button"
                                  variant="ghost"
                                  size="sm"
                                  className="h-7 px-2 text-xs"
                                  onClick={() => setRevisionModalItem(item)}
                                >
                                  <History className="h-3 w-3" aria-hidden="true" />
                                  History
                                </Button>
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  className="h-7 px-2 text-xs"
                                  onClick={() => {
                                    setSelectedContent(item);
                                    setStudioTab("studio");
                                  }}
                                >
                                  Open
                                </Button>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>

                    {/* Desktop/Tablet Table */}
                    <div className="hidden sm:block">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Format &amp; Brief</TableHead>
                            <TableHead>Campaign</TableHead>
                            <TableHead>Platform</TableHead>
                            <TableHead>Review Status</TableHead>
                            <TableHead>Knowledge</TableHead>
                            <TableHead>Last Updated</TableHead>
                            <TableHead className="text-right">Actions</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {items.map((item) => {
                            const campName = item.campaign_id
                              ? campaignNameMap.get(item.campaign_id) ?? "Campaign"
                              : "Standalone";
                            const prov = classifyKnowledgeProvenance(item.rag_sources);
                            return (
                              <TableRow key={item.id}>
                                <TableCell>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setSelectedContent(item);
                                      setStudioTab("studio");
                                    }}
                                    className="max-w-sm space-y-1 text-left cursor-pointer"
                                  >
                                    <div className="flex items-center gap-2">
                                      <span className="font-medium text-foreground hover:text-primary">
                                        {inferFormatBadgeLabel(item.prompt_brief, item.content_type)}
                                      </span>
                                      <DataOriginBadge origin={item.data_origin} />
                                    </div>
                                    <p className="line-clamp-1 text-xs text-muted-foreground">
                                      {item.prompt_brief.replace(/\[Studio Format:[^\]]+\]\s*/i, "")}
                                    </p>
                                  </button>
                                </TableCell>
                                <TableCell className="text-xs text-muted-foreground">
                                  {campName}
                                </TableCell>
                                <TableCell>
                                  <Badge variant="neutral">{humanizeEnum(item.platform)}</Badge>
                                </TableCell>
                                <TableCell>
                                  <StatusBadge status={item.status} />
                                </TableCell>
                                <TableCell className="text-xs text-muted-foreground">
                                  {prov === "retrieved"
                                    ? `${item.rag_sources.length} retrieved`
                                    : prov === "historical"
                                      ? `${item.rag_sources.length} historical ref`
                                      : "Brief only"}
                                </TableCell>
                                <TableCell className="text-xs text-muted-foreground tabular-nums">
                                  {formatDateTime(item.updated_at)}
                                </TableCell>
                                <TableCell className="text-right">
                                  <div className="inline-flex items-center gap-1">
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="sm"
                                      className="h-7 px-2 text-xs"
                                      onClick={() => setRevisionModalItem(item)}
                                    >
                                      <History className="h-3.5 w-3.5" aria-hidden="true" />
                                      Revisions
                                    </Button>
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="sm"
                                      className="h-7 px-2.5 text-xs"
                                      onClick={() => {
                                        setSelectedContent(item);
                                        setStudioTab("studio");
                                      }}
                                    >
                                      Open
                                    </Button>
                                  </div>
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          ) : librarySubTab === "deliverables" ? (
            <Card className="min-w-0">
              <CardHeader className="border-b border-border/70">
                <CardTitle className="font-editorial text-lg font-normal">
                  Assigned Creator Deliverables
                </CardTitle>
                <CardDescription>
                  External filming and production deliverables assigned to creators under workspace
                  campaigns (separate from studio-generated scripts and briefs).
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                {deliverablesQuery.isLoading ? (
                  <div className="space-y-3 p-6">
                    <Skeleton className="h-10 w-full" />
                  </div>
                ) : filteredDeliverables.length === 0 ? (
                  <div className="p-6">
                    <EmptyState
                      icon={Users}
                      title="No creator deliverables match these filters"
                      description="Clear campaign/creator filters or assign creators under Campaigns."
                    />
                  </div>
                ) : (
                  <>
                    <div className="divide-y divide-border p-4 sm:hidden">
                      {filteredDeliverables.map((d) => (
                        <div key={d.id} className="space-y-1.5 py-3 first:pt-0 last:pb-0">
                          <div className="flex items-start justify-between gap-2">
                            <span className="text-sm font-semibold text-foreground">
                              {d.deliverable_type}
                            </span>
                            <StatusBadge status={d.status} className="shrink-0" />
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {d.creator_name} ({d.creator_handle}) · {d.campaignName}
                          </p>
                          <p className="text-[11px] text-muted-foreground tabular-nums">
                            Due {formatDate(d.due_date)}
                          </p>
                        </div>
                      ))}
                    </div>
                    <div className="hidden sm:block">
                      <Table>
                        <TableHeader>
                          <TableRow>
                            <TableHead>Deliverable</TableHead>
                            <TableHead>Creator</TableHead>
                            <TableHead>Campaign</TableHead>
                            <TableHead>Status</TableHead>
                            <TableHead className="text-right">Due Date</TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {filteredDeliverables.map((d) => (
                            <TableRow key={d.id}>
                              <TableCell className="font-medium text-foreground">
                                {d.deliverable_type}
                              </TableCell>
                              <TableCell className="text-xs text-muted-foreground">
                                {d.creator_name} ({d.creator_handle})
                              </TableCell>
                              <TableCell className="text-xs text-muted-foreground">
                                {d.campaignName}
                              </TableCell>
                              <TableCell>
                                <StatusBadge status={d.status} />
                              </TableCell>
                              <TableCell className="text-right text-xs text-muted-foreground tabular-nums">
                                {formatDate(d.due_date)}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </Table>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          ) : (
            <Card className="min-w-0">
              <CardHeader className="border-b border-border/70">
                <CardTitle className="font-editorial text-lg font-normal">
                  Creative Production Tasks
                </CardTitle>
                <CardDescription>
                  Action items scheduled for team execution (distinct from generated scripts and
                  creator filming deliverables).
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                {tasksQuery.isLoading ? (
                  <div className="space-y-3 p-6">
                    <Skeleton className="h-10 w-full" />
                  </div>
                ) : tasks.length === 0 ? (
                  <div className="p-6">
                    <EmptyState
                      icon={CheckSquare}
                      title="No creative tasks yet"
                      description="Creative tasks created by your team or confirmed assistant actions appear here."
                    />
                  </div>
                ) : (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Task</TableHead>
                        <TableHead>Platform</TableHead>
                        <TableHead>Priority</TableHead>
                        <TableHead>Status</TableHead>
                        <TableHead className="text-right">Due</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {tasks.map((task) => (
                        <TableRow key={task.id}>
                          <TableCell>
                            <div className="space-y-0.5">
                              <p className="font-medium text-foreground">{task.title}</p>
                              <p className="text-xs text-muted-foreground">{task.description}</p>
                            </div>
                          </TableCell>
                          <TableCell>
                            <Badge variant="neutral">{humanizeEnum(task.platform)}</Badge>
                          </TableCell>
                          <TableCell>
                            <Badge variant="outline">{humanizeEnum(task.priority)}</Badge>
                          </TableCell>
                          <TableCell>
                            <StatusBadge status={task.status} />
                          </TableCell>
                          <TableCell className="text-right text-xs text-muted-foreground">
                            {formatDate(task.due_date)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                )}
              </CardContent>
            </Card>
          )}
        </TabsContent>
      </Tabs>

      {/* Studio Library Revision History Modal */}
      <Dialog
        open={Boolean(revisionModalItem)}
        onOpenChange={(open) => {
          if (!open) setRevisionModalItem(null);
        }}
      >
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle className="font-editorial text-xl font-normal">
              Revision History
            </DialogTitle>
            <DialogDescription>
              {revisionModalItem
                ? `${inferFormatBadgeLabel(revisionModalItem.prompt_brief, revisionModalItem.content_type)} · ${humanizeEnum(revisionModalItem.platform)}`
                : ""}
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[60vh] space-y-2.5 overflow-y-auto pr-1">
            {revisionModalQuery.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : (revisionModalQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground">No revision history found.</p>
            ) : (
              (revisionModalQuery.data ?? []).map((rev, index) => (
                <div key={rev.id} className="rounded-md border border-border bg-[#faf8f4] p-3 text-xs">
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
              ))
            )}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
