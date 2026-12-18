import assert from "node:assert/strict";
import test from "node:test";

import {
  buildVideoPromptBrief,
  classifyKnowledgeProvenance,
  inferFormatBadgeLabel,
  parseConceptCards,
  parseHookCards,
  parseScriptProductionSheet,
  parseStoryboardScenes,
  parseStructuredSections,
} from "../../features/content/video-studio-utils.ts";

test("buildVideoPromptBrief stays within backend 2000 char limit and embeds duration and context", () => {
  const prompt = buildVideoPromptBrief({
    stage: "script",
    duration: "30s",
    platform: "tiktok",
    creativeBrief: "Show how our team turns one brand playbook into creator briefs in 15 minutes.",
    selectedAngle: "Monday morning reporting relief",
    selectedHook: "Stop chasing 6 spreadsheets every Monday.",
  });

  assert.ok(prompt.includes("[Studio Format: Video Script (30s)]"));
  assert.ok(prompt.includes("Selected Creative Angle: Monday morning reporting relief"));
  assert.ok(prompt.includes("Preferred Opening Hook: Stop chasing 6 spreadsheets every Monday."));
  assert.ok(prompt.length <= 2000);

  const oversized = buildVideoPromptBrief({
    stage: "storyboard",
    duration: "60s",
    platform: "youtube_shorts",
    creativeBrief: "A".repeat(2500),
  });
  assert.ok(oversized.length <= 2000);
});

test("inferFormatBadgeLabel extracts studio format tags and falls back to humanized enum", () => {
  assert.equal(
    inferFormatBadgeLabel("[Studio Format: Storyboard (30s)]\n\nBrief: ...", "creator_brief"),
    "Storyboard (30s)",
  );
  assert.equal(inferFormatBadgeLabel("30-second hook structure", "creator_brief"), "Creator Brief");
});

test("parseConceptCards extracts separate concept comparison cards", () => {
  const markdown = `
## Concept 1: The Monday Reset
- **Creative Angle:** Contrast manual spreadsheet chaos with one unified studio brief.
- **Hook:** Still stitching 6 tabs before your Monday creator sync?
- **Audience Appeal:** Hits an immediate weekly pain point for lean marketing leads.
- **Creative Rationale:** Visual before/after contrast earns high saves on TikTok.

## Concept 2: Brand Playbook in 60s
- **Creative Angle:** Speed-run turning brand guidelines into a filming brief.
- **Hook:** Watch us turn a 20-page PDF into a creator script in 60 seconds.
- **Audience Appeal:** Practical speed demo without hype.
- **Creative Rationale:** Demonstrates tangible creative workflow velocity.
`;

  const concepts = parseConceptCards(markdown);
  assert.equal(concepts.length, 2);
  assert.equal(concepts[0]?.title, "Concept 1: The Monday Reset");
  assert.equal(concepts[0]?.hook, "Still stitching 6 tabs before your Monday creator sync?");
  assert.equal(
    concepts[1]?.creativeRationale,
    "Demonstrates tangible creative workflow velocity.",
  );
});

test("parseHookCards extracts distinct hook comparison cards", () => {
  const markdown = `
## Hook 1: Curiosity
- **Hook Line:** Most creator briefs fail before the camera even turns on.
- **Visual Action:** Creator sets coffee down and flips laptop toward lens.
- **On-Screen Text:** Why creator videos flop
- **Why It Works:** Challenges an implicit assumption in 2 seconds.
`;

  const hooks = parseHookCards(markdown);
  assert.equal(hooks.length, 1);
  assert.equal(hooks[0]?.onScreenText, "Why creator videos flop");
  assert.equal(hooks[0]?.visualAction, "Creator sets coffee down and flips laptop toward lens.");
});

test("parseScriptProductionSheet extracts hook, numbered scenes, b-roll, dialogue, on-screen text, and CTA", () => {
  const markdown = `
## Opening Hook
Here is how our marketing team cut creator brief prep from 3 hours to 15 minutes.

## Scene 1: The Morning Bottleneck
- **Timestamp:** 0:00 - 0:05
- **Visual Direction:** Handheld close-up at desk with messy spreadsheets on monitor
- **Spoken Dialogue:** Every Monday used to start with three hours of chasing creator notes.
- **On-Screen Text:** 3 hours -> 15 mins
- **B-Roll Suggestions:** Quick cut of open browser tabs closing one by one

## Scene 2: Studio Storyboard Handoff
- **Timestamp:** 0:05 - 0:22
- **Visual Direction:** Over-the-shoulder screen capture of structured script scenes
- **Spoken Dialogue:** Now we pull our angle, hook, and shot list straight into one review sheet.
- **On-Screen Text:** One brief. Ready to shoot.
- **B-Roll Suggestions:** Creator filming ring-light setup and reviewing phone script

## Closing CTA
Save this workflow and share it with the marketer running your next creator sprint.
`;

  const sheet = parseScriptProductionSheet(markdown);
  assert.ok(sheet);
  assert.equal(
    sheet.hook,
    "Here is how our marketing team cut creator brief prep from 3 hours to 15 minutes.",
  );
  assert.equal(sheet.scenes.length, 2);
  assert.equal(sheet.scenes[0]?.sceneNumber, 1);
  assert.equal(sheet.scenes[0]?.sceneTitle, "The Morning Bottleneck");
  assert.equal(sheet.scenes[0]?.timestamp, "0:00 - 0:05");
  assert.equal(
    sheet.scenes[0]?.bRollSuggestions,
    "Quick cut of open browser tabs closing one by one",
  );
  assert.equal(sheet.scenes[1]?.sceneNumber, 2);
  assert.equal(sheet.scenes[1]?.onScreenText, "One brief. Ready to shoot.");
  assert.equal(
    sheet.cta,
    "Save this workflow and share it with the marketer running your next creator sprint.",
  );

  // Backward-compatible storyboard view remains consistent
  const scenes = parseStoryboardScenes(markdown);
  assert.equal(scenes.length, 2);
  assert.equal(scenes[0]?.timecode, "0:00 - 0:05");

  const sections = parseStructuredSections(markdown);
  assert.equal(sections.length, 4);
});

test("classifyKnowledgeProvenance accurately distinguishes retrieved, historical, and ungrounded items", () => {
  assert.equal(classifyKnowledgeProvenance([]), "ungrounded");
  assert.equal(
    classifyKnowledgeProvenance([
      {
        document_id: "doc-1",
        document_name: "Playbook.pdf",
        title: "Playbook",
        category: "brand_guidelines",
        page_number: null,
        chunk_id: null,
        score: null,
        excerpt: null,
      },
    ]),
    "historical",
  );
  assert.equal(
    classifyKnowledgeProvenance([
      {
        document_id: "doc-1",
        document_name: "Playbook.pdf",
        title: "Playbook",
        category: "brand_guidelines",
        page_number: 2,
        chunk_id: "chunk-1",
        score: 0.84,
        excerpt: "Keep opening hooks direct and human.",
      },
    ]),
    "retrieved",
  );
});
