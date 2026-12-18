import assert from "node:assert/strict";
import test from "node:test";

import { buildQueryString, parseApiErrorPayload } from "../api/client.ts";
import { formatBytes, formatCurrency, formatPercent, humanizeEnum } from "../utils/format.ts";
import { loginSchema } from "../validations/auth.ts";

test("loginSchema validates email and password rules", () => {
  const valid = loginSchema.safeParse({
    email: "  marketer@growthdesk.ai ",
    password: "MarketerDemo!2026",
  });
  assert.equal(valid.success, true);
  if (valid.success) {
    assert.equal(valid.data.email, "marketer@growthdesk.ai");
  }

  const badEmail = loginSchema.safeParse({ email: "not-an-email", password: "password123" });
  assert.equal(badEmail.success, false);

  const shortPass = loginSchema.safeParse({ email: "user@growthdesk.ai", password: "123" });
  assert.equal(shortPass.success, false);
});

test("format helpers format numbers, bytes, currency, and enums safely", () => {
  assert.equal(formatCurrency(12500), "$12,500");
  assert.equal(formatCurrency(null), "—");
  assert.equal(formatPercent(4.256), "4.26%");
  assert.equal(formatBytes(2048), "2.0 KB");
  assert.equal(humanizeEnum("in_review"), "In Review");
});

test("buildQueryString skips empty values and parseApiErrorPayload extracts setup_hint", () => {
  const qs = buildQueryString({
    status: "active",
    search: "",
    empty: undefined,
    page: 2,
  });
  assert.equal(qs, "?status=active&page=2");

  const err = parseApiErrorPayload(503, {
    detail: "Groq LLM is unavailable",
    error_code: "integration_unavailable",
    setup_hint: "Set GROQ_API_KEY in .env",
  });
  assert.equal(err.status, 503);
  assert.equal(err.errorCode, "integration_unavailable");
  assert.equal(err.setupHint, "Set GROQ_API_KEY in .env");
});
