import assert from "node:assert/strict";
import test from "node:test";

import { contentApi } from "../api/client.ts";
import {
  buildVideoPromptBrief,
  parseScriptProductionSheet,
} from "../../features/content/video-studio-utils.ts";
import type { ContentDetailRead, ContentRead } from "../../types/api.ts";

test("end-to-end mocked video studio workflow preserves structured script across generate, edit, reopen, and review submission", async () => {
  const originalFetch = globalThis.fetch;
  const store = new Map<string, ContentDetailRead>();
  let idSeq = 1;

  const sampleScriptBody = `
## Opening Hook
Stop spending Mondays stitching spreadsheets before creator shoots.

## Scene 1: Problem Framing
- **Timestamp:** 0:00 - 0:04
- **Visual Direction:** Tight shot on desk with scattered sticky notes
- **Spoken Dialogue:** Most organic teams lose hours translating docs into filming briefs.
- **On-Screen Text:** Brief prep takes too long
- **B-Roll Suggestions:** Fast cuts of calendar alerts and tab switching

## Scene 2: Workflow Demo
- **Timestamp:** 0:04 - 0:24
- **Visual Direction:** Screen capture of Content Studio script sheet
- **Spoken Dialogue:** One workspace aligns angle, hook, scene pacing, and editorial sign-off.
- **On-Screen Text:** Script to approval in one view
- **B-Roll Suggestions:** Creator filming selfie clip while checking shot list

## Closing CTA
Follow for more organic creative ops playbooks.
`.trim();

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : null;

    if (url.endsWith("/api/proxy/content/generate") && method === "POST") {
      const id = `content-${idSeq++}`;
      const isScript = String(body.prompt_brief).includes("Video Script");
      const generatedBody = isScript ? sampleScriptBody : `## Section 1\nGenerated for ${body.platform}`;
      const now = new Date().toISOString();
      const record: ContentDetailRead = {
        id,
        workspace_id: "ws-1",
        campaign_id: body.campaign_id ?? null,
        asset_id: null,
        created_by_user_id: "user-1",
        content_type: body.content_type,
        platform: body.platform,
        tone: body.tone,
        prompt_brief: body.prompt_brief,
        generated_body: generatedBody,
        used_rag_doc_ids: [],
        rag_sources: [],
        model_name: "llama-3.3-70b-versatile",
        status: "draft",
        review_notes: null,
        reviewed_by_user_id: null,
        reviewed_at: null,
        approved_at: null,
        publish_target: null,
        external_publish_id: null,
        published_at: null,
        data_origin: "user_created",
        created_at: now,
        updated_at: now,
        revisions: [
          {
            id: `rev-${id}-1`,
            content_id: id,
            previous_status: "draft",
            new_status: "draft",
            body_snapshot: generatedBody,
            changed_by_user_id: "user-1",
            note: "AI generated initial draft.",
            created_at: now,
          },
        ],
      };
      store.set(id, record);
      return new Response(JSON.stringify(record), { status: 201 });
    }

    const patchMatch = url.match(/\/api\/proxy\/content\/([^/]+)$/);
    if (patchMatch && method === "PATCH") {
      const existing = store.get(patchMatch[1]!)!;
      const updatedBody = body.generated_body ?? existing.generated_body;
      existing.generated_body = updatedBody;
      existing.revisions.push({
        id: `rev-${existing.id}-${existing.revisions.length + 1}`,
        content_id: existing.id,
        previous_status: existing.status,
        new_status: "draft",
        body_snapshot: updatedBody,
        changed_by_user_id: "user-1",
        note: body.edit_note ?? "Updated draft content.",
        created_at: new Date().toISOString(),
      });
      return new Response(JSON.stringify(existing), { status: 200 });
    }

    const detailMatch = url.match(/\/api\/proxy\/content\/([^/]+)$/);
    if (detailMatch && method === "GET") {
      const existing = store.get(detailMatch[1]!)!;
      return new Response(JSON.stringify(existing), { status: 200 });
    }

    const submitMatch = url.match(/\/api\/proxy\/content\/([^/]+)\/submit-review$/);
    if (submitMatch && method === "POST") {
      const existing = store.get(submitMatch[1]!)!;
      existing.status = "in_review";
      existing.revisions.push({
        id: `rev-${existing.id}-${existing.revisions.length + 1}`,
        content_id: existing.id,
        previous_status: "draft",
        new_status: "in_review",
        body_snapshot: existing.generated_body,
        changed_by_user_id: "user-1",
        note: "Submitted for editorial review.",
        created_at: new Date().toISOString(),
      });
      return new Response(JSON.stringify(existing), { status: 200 });
    }

    return new Response(JSON.stringify({ detail: "Unexpected route" }), { status: 404 });
  }) as typeof fetch;

  try {
    // Steps 1-7 sequence
    const concepts: ContentRead = await contentApi.generate("ws-1", {
      content_type: "creator_brief",
      platform: "tiktok",
      tone: "conversational",
      prompt_brief: buildVideoPromptBrief({
        stage: "concepts",
        duration: "30s",
        platform: "tiktok",
        creativeBrief: "Organic B2B workflow brief",
      }),
      use_brand_knowledge: false,
    });
    assert.equal(concepts.status, "draft");

    const hooks = await contentApi.generate("ws-1", {
      content_type: "ad_copy",
      platform: "tiktok",
      tone: "conversational",
      prompt_brief: buildVideoPromptBrief({
        stage: "hooks",
        duration: "30s",
        platform: "tiktok",
        creativeBrief: "Organic B2B workflow brief",
        selectedAngle: "Monday relief",
      }),
      use_brand_knowledge: false,
    });
    assert.equal(hooks.status, "draft");

    const script = await contentApi.generate("ws-1", {
      content_type: "creator_brief",
      platform: "tiktok",
      tone: "conversational",
      prompt_brief: buildVideoPromptBrief({
        stage: "script",
        duration: "30s",
        platform: "tiktok",
        creativeBrief: "Organic B2B workflow brief",
        selectedHook: "Stop spending Mondays stitching spreadsheets.",
      }),
      use_brand_knowledge: false,
    });

    // Edit structured script and verify persistence upon reopening
    const editedBody = script.generated_body.replace(
      "Follow for more organic creative ops playbooks.",
      "Save this clip and comment STUDIO for our brief checklist.",
    );
    await contentApi.update("ws-1", script.id, {
      generated_body: editedBody,
      edit_note: "Sharpened closing CTA",
    });

    const submitted = await contentApi.submitReview("ws-1", script.id);
    assert.equal(submitted.status, "in_review");

    // Reopen and verify structured sheet survives intact
    const reopened = await contentApi.getDetail("ws-1", script.id);
    assert.equal(reopened.revisions.length, 3);
    const sheet = parseScriptProductionSheet(reopened.generated_body);
    assert.ok(sheet);
    assert.equal(sheet.scenes.length, 2);
    assert.equal(sheet.cta, "Save this clip and comment STUDIO for our brief checklist.");
  } finally {
    globalThis.fetch = originalFetch;
  }
});
