import assert from "node:assert/strict";
import test from "node:test";

import { campaignsApi, contentApi } from "../api/client.ts";
import {
  computeDeadlineInfo,
  DELIVERABLE_TRANSITIONS,
  describeDeliverableStage,
  formatActorReference,
} from "../../features/pipeline/pipeline-utils.ts";

test("computeDeadlineInfo detects overdue, due today, upcoming, scheduled, and completed deadlines", () => {
  const ref = new Date(2026, 11, 18); // Dec 18, 2026

  const overdue = computeDeadlineInfo("2026-12-15", "briefed", ref);
  assert.equal(overdue?.urgency, "overdue");
  assert.equal(overdue?.label, "Overdue 3d");

  const dueToday = computeDeadlineInfo("2026-12-18", "in_review", ref);
  assert.equal(dueToday?.urgency, "due_today");
  assert.equal(dueToday?.label, "Due today");

  const upcoming = computeDeadlineInfo("2026-12-22", "assigned", ref);
  assert.equal(upcoming?.urgency, "upcoming");
  assert.equal(upcoming?.label, "Due in 4d");

  const scheduled = computeDeadlineInfo("2026-12-31", "assigned", ref);
  assert.equal(scheduled?.urgency, "scheduled");

  const completed = computeDeadlineInfo("2026-12-10", "published", ref);
  assert.equal(completed?.urgency, "completed");
});

test("DELIVERABLE_TRANSITIONS mirrors backend DeliverableStatus state machine", () => {
  assert.deepEqual(
    DELIVERABLE_TRANSITIONS.assigned.map((t) => t.nextStatus),
    ["briefed"],
  );
  assert.deepEqual(
    DELIVERABLE_TRANSITIONS.briefed.map((t) => t.nextStatus),
    ["in_review", "assigned"],
  );
  assert.deepEqual(
    DELIVERABLE_TRANSITIONS.in_review.map((t) => t.nextStatus),
    ["published", "briefed"],
  );
  assert.equal(DELIVERABLE_TRANSITIONS.published.length, 0);
  assert.equal(describeDeliverableStage("in_review"), "Submitted (in review)");
});

test("formatActorReference distinguishes current user, teammates, and system seed", () => {
  assert.equal(formatActorReference(null, "u1", "Alex"), "System / Demo seed");
  assert.equal(formatActorReference("u1", "u1", "Alex Morgan"), "Alex Morgan (You)");
  assert.equal(formatActorReference("12345678-abcd-0000", "u1", "Alex"), "Team member (12345678)");
});

test("pipeline mocked workflow supports approve, request-changes, deliverable handoff, and status update", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === "string" ? input : input.toString();
    const method = (init?.method ?? "GET").toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : {};

    if (url.endsWith("/api/proxy/content/c1/request-changes") && method === "POST") {
      return new Response(
        JSON.stringify({ id: "c1", status: "draft", review_notes: body.review_notes }),
        { status: 200 },
      );
    }
    if (url.endsWith("/api/proxy/content/c1/approve") && method === "POST") {
      return new Response(
        JSON.stringify({ id: "c1", status: "approved", review_notes: body.review_notes ?? null }),
        { status: 200 },
      );
    }
    if (url.endsWith("/api/proxy/campaigns/camp1/creators") && method === "POST") {
      return new Response(
        JSON.stringify({
          id: "a9",
          campaign_id: "camp1",
          creator_id: body.creator_id,
          creator_name: "Devon Brooks",
          creator_handle: "@devoncreates",
          creator_platform: "instagram",
          deliverable_type: body.deliverable_type,
          fee: body.fee,
          status: "assigned",
          due_date: body.due_date,
          asset_id: null,
          created_at: new Date().toISOString(),
        }),
        { status: 201 },
      );
    }
    if (url.endsWith("/api/proxy/campaigns/camp1/creators/a9") && method === "PATCH") {
      return new Response(
        JSON.stringify({
          id: "a9",
          campaign_id: "camp1",
          creator_id: "cr1",
          creator_name: "Devon Brooks",
          creator_handle: "@devoncreates",
          creator_platform: "instagram",
          deliverable_type: "1x 30s Reel",
          fee: 1500,
          status: body.status,
          due_date: "2026-12-28",
          asset_id: null,
          created_at: new Date().toISOString(),
        }),
        { status: 200 },
      );
    }
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
  }) as typeof fetch;

  try {
    const returned = await contentApi.requestChanges("ws1", "c1", "Tighten opening 3 seconds");
    assert.equal(returned.status, "draft");
    assert.equal(returned.review_notes, "Tighten opening 3 seconds");

    const approved = await contentApi.approve("ws1", "c1", "Approved for Q4 shoot");
    assert.equal(approved.status, "approved");

    const handoff = await campaignsApi.assignCreator("ws1", "camp1", {
      creator_id: "cr1",
      deliverable_type: "1x 30s Reel",
      fee: 1500,
      due_date: "2026-12-28",
    });
    assert.equal(handoff.status, "assigned");

    const briefed = await campaignsApi.updateAssignment("ws1", "camp1", handoff.id, {
      status: "briefed",
    });
    assert.equal(briefed.status, "briefed");
  } finally {
    globalThis.fetch = originalFetch;
  }
});
