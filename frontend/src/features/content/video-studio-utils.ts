import type { ContentSourceRef, ContentType } from "../../types/api.ts";

export type VideoStudioStageId =
  | "concepts"
  | "hooks"
  | "script"
  | "storyboard"
  | "captions"
  | "creator_brief";

export type WorkflowStepId = "brief" | VideoStudioStageId | "approval";

export type ScriptDuration = "15s" | "30s" | "60s";

export interface VideoStudioStageMeta {
  id: VideoStudioStageId;
  stepNumber: string;
  label: string;
  shortLabel: string;
  description: string;
  guidance: string;
  backendContentType: ContentType;
}

export interface WorkflowStepperItem {
  id: WorkflowStepId;
  stepNumber: string;
  label: string;
  stageId?: VideoStudioStageId;
}

export const WORKFLOW_STEPPER_ITEMS: WorkflowStepperItem[] = [
  { id: "brief", stepNumber: "01", label: "Brief" },
  { id: "concepts", stepNumber: "02", label: "Concepts", stageId: "concepts" },
  { id: "hooks", stepNumber: "03", label: "Hooks", stageId: "hooks" },
  { id: "script", stepNumber: "04", label: "Script", stageId: "script" },
  { id: "storyboard", stepNumber: "05", label: "Storyboard", stageId: "storyboard" },
  { id: "captions", stepNumber: "06", label: "Captions", stageId: "captions" },
  { id: "creator_brief", stepNumber: "07", label: "Creator Brief", stageId: "creator_brief" },
  { id: "approval", stepNumber: "08", label: "Review" },
];

export const VIDEO_STUDIO_STAGES: VideoStudioStageMeta[] = [
  {
    id: "concepts",
    stepNumber: "02",
    label: "Creative Concepts",
    shortLabel: "Concepts",
    description: "Generate 3 distinct organic video angles with audience appeal and rationale.",
    guidance: "Compare the 3 creative angles below, select the strongest one, and carry it into Hooks.",
    backendContentType: "creator_brief",
  },
  {
    id: "hooks",
    stepNumber: "03",
    label: "Hook Comparison",
    shortLabel: "Hooks",
    description: "Compare 5 opening hooks (0–3s) across curiosity, contrarian, and proof styles.",
    guidance: "Pick the opening hook that best stops the scroll and carry it into your Video Script.",
    backendContentType: "ad_copy",
  },
  {
    id: "script",
    stepNumber: "04",
    label: "Video Script",
    shortLabel: "Script",
    description: "Develop a paced 15s, 30s, or 60s structured production script sheet.",
    guidance: "Review every scene's visual direction, dialogue, on-screen text, and B-roll before storyboarding.",
    backendContentType: "creator_brief",
  },
  {
    id: "storyboard",
    stepNumber: "05",
    label: "Storyboard",
    shortLabel: "Storyboard",
    description: "Scene-by-scene shot breakdown with timestamps, B-roll, dialogue, and text overlays.",
    guidance: "Verify camera framing, B-roll shots, and pacing, then draft platform captions.",
    backendContentType: "creator_brief",
  },
  {
    id: "captions",
    stepNumber: "06",
    label: "Captions & CTAs",
    shortLabel: "Captions",
    description: "Draft platform-native captions and organic conversion CTAs.",
    guidance: "Select your caption and CTA pairing, then assemble the Creator Production Brief.",
    backendContentType: "social_post",
  },
  {
    id: "creator_brief",
    stepNumber: "07",
    label: "Creator Production Brief",
    shortLabel: "Creator Brief",
    description: "Package filming guardrails, hooks, shot checklist, and talking points for creators.",
    guidance: "Edit any guardrails, save your revision, and submit for editorial approval.",
    backendContentType: "creator_brief",
  },
];

export const VIDEO_PLATFORMS = [
  { value: "tiktok", label: "TikTok" },
  { value: "instagram_reels", label: "Instagram Reels" },
  { value: "youtube_shorts", label: "YouTube Shorts" },
  { value: "linkedin", label: "LinkedIn Video" },
] as const;

export const STUDIO_TONES = [
  { value: "conversational", label: "Conversational & Authentic" },
  { value: "storytelling", label: "Editorial Storytelling" },
  { value: "educational", label: "Educational / How-To" },
  { value: "direct_founder", label: "Founder POV" },
  { value: "authoritative", label: "Executive / Authoritative" },
] as const;

export interface SampleBriefPreset {
  id: string;
  label: string;
  platform: string;
  tone: string;
  duration: ScriptDuration;
  stage: VideoStudioStageId;
  brief: string;
}

export const SAMPLE_VIDEO_BRIEFS: SampleBriefPreset[] = [
  {
    id: "pain-to-proof",
    label: "30s Workflow Proof Reel",
    platform: "tiktok",
    tone: "conversational",
    duration: "30s",
    stage: "concepts",
    brief:
      "Target audience: B2B marketing leads overwhelmed by disconnected creator spreadsheets and scattered brand docs. Core message: show how our team turns one brand playbook into creator-ready organic video briefs in 15 minutes. Goal: drive organic saves and demo inquiries.",
  },
  {
    id: "founder-pov-angles",
    label: "Founder POV Concept Sprint",
    platform: "instagram_reels",
    tone: "direct_founder",
    duration: "30s",
    stage: "concepts",
    brief:
      "Explore 3 organic video angles explaining why creative quality and creator education beat paid-ad fatigue for sustainable brand revenue.",
  },
  {
    id: "ugc-creator-brief",
    label: "Creator Filming Brief",
    platform: "youtube_shorts",
    tone: "educational",
    duration: "60s",
    stage: "creator_brief",
    brief:
      "Prepare a filming-ready creator production brief for a 60-second product walkthrough showing real campaign review workflows, opening with a relatable Monday morning reporting headache.",
  },
];

export interface PromptBuildInput {
  stage: VideoStudioStageId;
  duration: ScriptDuration;
  platform: string;
  creativeBrief: string;
  selectedAngle?: string;
  selectedHook?: string;
}

export function buildVideoPromptBrief(input: PromptBuildInput): string {
  const stageMeta = VIDEO_STUDIO_STAGES.find((s) => s.id === input.stage) ?? VIDEO_STUDIO_STAGES[0]!;
  const parts: string[] = [
    `[Studio Format: ${stageMeta.label}${input.stage === "script" || input.stage === "storyboard" ? ` (${input.duration})` : ""}]`,
    `Brief: ${input.creativeBrief.trim()}`,
  ];

  if (input.selectedAngle?.trim()) {
    parts.push(`Selected Creative Angle: ${input.selectedAngle.trim()}`);
  }
  if (input.selectedHook?.trim()) {
    parts.push(`Preferred Opening Hook: ${input.selectedHook.trim()}`);
  }

  const formatInstruction: Record<VideoStudioStageId, string> = {
    concepts:
      "Output exactly 3 distinct organic video concepts using Markdown headings `## Concept 1: <Title>`, `## Concept 2: <Title>`, `## Concept 3: <Title>`. Under each concept use these exact labeled bullet lines:\n- **Creative Angle:** ...\n- **Hook:** ...\n- **Audience Appeal:** ...\n- **Creative Rationale:** ...",
    hooks:
      "Output 5 opening hooks (0–3s) using Markdown headings `## Hook 1: <Style>`, etc. Cover Curiosity, Contrarian, Story-led, Outcome-first, and Visual Pattern-Interrupt. Under each heading use exact bullet lines:\n- **Hook Line:** ...\n- **Visual Action:** ...\n- **On-Screen Text:** ...\n- **Why It Works:** ...",
    script: `Output a structured ${input.duration} organic video production script. Start with \`## Opening Hook\`, then numbered scenes \`## Scene 1: <Title>\`, \`## Scene 2: <Title>\`, \`## Scene 3: <Title>\` (add Scene 4 for 60s), and end with \`## Closing CTA\`. Under EVERY scene use these exact labeled bullet lines:\n- **Timestamp:** ...\n- **Visual Direction:** ...\n- **Spoken Dialogue:** ...\n- **On-Screen Text:** ...\n- **B-Roll Suggestions:** ...`,
    storyboard: `Output a scene-by-scene ${input.duration} storyboard with numbered headings \`## Scene 1: <Title>\`, \`## Scene 2: <Title>\`, etc. Under every scene provide exact bullet lines:\n- **Timestamp:** ...\n- **Visual Direction:** ...\n- **Spoken Dialogue:** ...\n- **On-Screen Text:** ...\n- **B-Roll Suggestions:** ...`,
    captions:
      "Output 3 platform-ready organic captions (`## Short & Punchy`, `## Story & Context`, `## Discussion Prompt`) plus `## CTA Options` and `## Topic Tags`.",
    creator_brief:
      "Output a creator-ready production brief with headings: `## Deliverable Overview`, `## Brand Guardrails`, `## Opening Hook Options`, `## Shot & B-Roll Checklist`, `## Talking Points & CTA`, and `## Do's & Don'ts`.",
  };

  parts.push(formatInstruction[input.stage]);

  // Keep strictly within backend ContentGenerateRequest.prompt_brief max_length=2000
  const combined = parts.join("\n\n");
  return combined.length > 1950 ? `${combined.slice(0, 1947)}...` : combined;
}

export interface ParsedSection {
  title: string;
  body: string;
}

export interface ParsedConceptCard {
  title: string;
  creativeAngle: string;
  hook: string;
  audienceAppeal: string;
  creativeRationale: string;
}

export interface ParsedHookCard {
  title: string;
  hookLine: string;
  visualAction: string;
  onScreenText: string;
  whyItWorks: string;
}

export interface ParsedProductionScene {
  sceneNumber: number;
  sceneTitle: string;
  timestamp: string;
  visualDirection: string;
  spokenDialogue: string;
  onScreenText: string;
  bRollSuggestions: string;
}

export interface ParsedScriptProductionSheet {
  hook: string;
  scenes: ParsedProductionScene[];
  cta: string;
}

export type ProvenanceMode = "retrieved" | "historical" | "ungrounded";

export function classifyKnowledgeProvenance(sources: ContentSourceRef[]): ProvenanceMode {
  if (!sources || sources.length === 0) {
    return "ungrounded";
  }
  const hasRetrievedEvidence = sources.some(
    (s) => Boolean(s.excerpt?.trim()) || (s.score !== null && s.score !== undefined && s.score > 0),
  );
  return hasRetrievedEvidence ? "retrieved" : "historical";
}

export function inferFormatBadgeLabel(promptBrief: string, fallbackContentType: string): string {
  const match = promptBrief.match(/\[Studio Format:\s*([^\]]+)\]/i);
  if (match && match[1]) {
    return match[1].trim();
  }
  return fallbackContentType
    .split("_")
    .map((p) => (p ? p.charAt(0).toUpperCase() + p.slice(1) : ""))
    .join(" ");
}

export function inferStageFromPromptBrief(promptBrief: string): VideoStudioStageId | null {
  const label = promptBrief.match(/\[Studio Format:\s*([^\]]+)\]/i)?.[1]?.toLowerCase() ?? "";
  if (label.includes("concept")) return "concepts";
  if (label.includes("hook")) return "hooks";
  if (label.includes("storyboard")) return "storyboard";
  if (label.includes("script")) return "script";
  if (label.includes("caption")) return "captions";
  if (label.includes("creator") || label.includes("brief")) return "creator_brief";
  return null;
}

export function parseStructuredSections(markdown: string): ParsedSection[] {
  const lines = markdown.split(/\r?\n/);
  const sections: ParsedSection[] = [];
  let currentTitle: string | null = null;
  let buffer: string[] = [];

  for (const line of lines) {
    const headingMatch = line.match(/^#{2,3}\s+(.+)$/);
    if (headingMatch && headingMatch[1]) {
      if (currentTitle !== null || buffer.some((l) => l.trim().length > 0)) {
        sections.push({
          title: currentTitle ?? "Overview",
          body: buffer.join("\n").trim(),
        });
      }
      currentTitle = headingMatch[1].trim();
      buffer = [];
    } else {
      buffer.push(line);
    }
  }

  if (currentTitle !== null || buffer.some((l) => l.trim().length > 0)) {
    sections.push({
      title: currentTitle ?? "Draft Copy",
      body: buffer.join("\n").trim(),
    });
  }

  return sections.filter((s) => s.body.length > 0 || sections.length === 1);
}

function extractBulletField(block: string, labels: string[]): string {
  for (const label of labels) {
    const re = new RegExp(`(?:^|\\n)\\s*(?:[-*]\\s*)?\\**${label}:?\\**\\s*(.+)`, "i");
    const match = block.match(re);
    if (match && match[1]) {
      return match[1].replace(/^\*+\s*/, "").trim();
    }
  }
  return "";
}

export function parseConceptCards(markdown: string): ParsedConceptCard[] {
  const sections = parseStructuredSections(markdown);
  const cards: ParsedConceptCard[] = [];

  for (const sec of sections) {
    const isConcept =
      /^concept\s*\d+/i.test(sec.title) ||
      /creative angle/i.test(sec.body) ||
      /creative rationale/i.test(sec.body);
    if (!isConcept) continue;

    const creativeAngle = extractBulletField(sec.body, ["Creative Angle", "Angle"]);
    const hook = extractBulletField(sec.body, ["Hook", "Opening Hook"]);
    const audienceAppeal = extractBulletField(sec.body, ["Audience Appeal", "Target Emotion"]);
    const creativeRationale = extractBulletField(sec.body, [
      "Creative Rationale",
      "Why It Works Organically",
      "Why It Works",
      "Core Message",
    ]);

    if (creativeAngle || hook || audienceAppeal || creativeRationale) {
      cards.push({
        title: sec.title,
        creativeAngle: creativeAngle || sec.title,
        hook: hook || "—",
        audienceAppeal: audienceAppeal || "—",
        creativeRationale: creativeRationale || "—",
      });
    }
  }

  return cards;
}

export function parseHookCards(markdown: string): ParsedHookCard[] {
  const sections = parseStructuredSections(markdown);
  const cards: ParsedHookCard[] = [];

  for (const sec of sections) {
    const isHook =
      /^hook\s*\d+/i.test(sec.title) ||
      /hook line/i.test(sec.body) ||
      /spoken line/i.test(sec.body);
    if (!isHook) continue;

    const hookLine = extractBulletField(sec.body, ["Hook Line", "Spoken Line", "Dialogue"]);
    const visualAction = extractBulletField(sec.body, ["Visual Action", "Visual"]);
    const onScreenText = extractBulletField(sec.body, ["On-Screen Text", "Text Overlay"]);
    const whyItWorks = extractBulletField(sec.body, ["Why It Works", "Why It Stops Scroll"]);

    if (hookLine || visualAction || onScreenText) {
      cards.push({
        title: sec.title,
        hookLine: hookLine || sec.body.split("\n")[0] || sec.title,
        visualAction: visualAction || "—",
        onScreenText: onScreenText || "—",
        whyItWorks: whyItWorks || "—",
      });
    }
  }

  return cards;
}

export function parseScriptProductionSheet(markdown: string): ParsedScriptProductionSheet | null {
  const sections = parseStructuredSections(markdown);
  if (sections.length === 0) return null;

  let hook = "";
  let cta = "";
  const scenes: ParsedProductionScene[] = [];

  for (const sec of sections) {
    const titleLower = sec.title.toLowerCase();
    const isExplicitScene =
      /scene\s*\d+/i.test(sec.title) ||
      /(?:timestamp|timecode|visual direction|spoken dialogue|b-roll)/i.test(sec.body);

    if (titleLower.includes("opening hook") || (titleLower.startsWith("hook") && !isExplicitScene)) {
      hook = sec.body.replace(/^[-*]\s*\**[^:]+:\**\s*/gim, "").trim() || sec.body;
      continue;
    }

    if (titleLower.includes("closing cta") || (titleLower.includes("cta") && !isExplicitScene)) {
      cta = sec.body.replace(/^[-*]\s*\**[^:]+:\**\s*/gim, "").trim() || sec.body;
      continue;
    }

    if (isExplicitScene) {
      const timestamp = extractBulletField(sec.body, ["Timestamp", "Timecode"]);
      const visualDirection = extractBulletField(sec.body, ["Visual Direction", "Visual"]);
      const spokenDialogue = extractBulletField(sec.body, [
        "Spoken Dialogue",
        "Dialogue",
        "Voiceover",
      ]);
      const onScreenText = extractBulletField(sec.body, ["On-Screen Text", "Text Overlay"]);
      const bRollSuggestions = extractBulletField(sec.body, [
        "B-Roll Suggestions",
        "B-Roll",
        "Visual / B-Roll",
      ]);

      scenes.push({
        sceneNumber: scenes.length + 1,
        sceneTitle: sec.title.replace(/^Scene\s*\d+\s*[:\-–]?\s*/i, "").trim() || `Scene ${scenes.length + 1}`,
        timestamp: timestamp || "—",
        visualDirection: visualDirection || "—",
        spokenDialogue: spokenDialogue || sec.body,
        onScreenText: onScreenText || "—",
        bRollSuggestions: bRollSuggestions || "—",
      });
    }
  }

  // Fallback: handle compact single-block scripts like "Hook (0-3s): '...' Show ... highlight ..."
  if (scenes.length === 0 && !hook) {
    const inlineHook = markdown.match(/Hook\s*\(([^)]+)\)\s*:\s*([^\n.]+(?:\.[^.\n]+)?)/i);
    if (inlineHook) {
      hook = inlineHook[2]?.trim() ?? "";
      const remainder = markdown.replace(inlineHook[0], "").trim();
      scenes.push({
        sceneNumber: 1,
        sceneTitle: "Opening Hook",
        timestamp: inlineHook[1]?.trim() ?? "0–3s",
        visualDirection: "Direct-to-camera creator opening",
        spokenDialogue: hook,
        onScreenText: hook.slice(0, 48),
        bRollSuggestions: "Capture natural creator workspace / product screen cut",
      });
      if (remainder) {
        scenes.push({
          sceneNumber: 2,
          sceneTitle: "Core Demonstration",
          timestamp: "3–30s",
          visualDirection: remainder,
          spokenDialogue: remainder,
          onScreenText: "Key workflow takeaway",
          bRollSuggestions: "Screen recording + close-up reaction cut",
        });
      }
      cta = "Save this workflow and follow for creator production tips.";
    }
  }

  if (scenes.length === 0 && !hook && !cta) {
    return null;
  }

  return {
    hook: hook || scenes[0]?.spokenDialogue || "",
    scenes,
    cta: cta || "Include organic engagement prompt in closing frame.",
  };
}

// Keep backward compatibility alias for any callers/tests
export function parseStoryboardScenes(markdown: string) {
  const sheet = parseScriptProductionSheet(markdown);
  if (!sheet) return [];
  return sheet.scenes.map((s) => ({
    sceneTitle: `Scene ${s.sceneNumber}: ${s.sceneTitle}`,
    timecode: s.timestamp,
    visualBRoll: s.bRollSuggestions !== "—" ? s.bRollSuggestions : s.visualDirection,
    dialogue: s.spokenDialogue,
    onScreenText: s.onScreenText,
  }));
}
