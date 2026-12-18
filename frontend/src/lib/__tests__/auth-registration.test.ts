import assert from "node:assert/strict";
import test from "node:test";

import { buildCookieOptions, extractBackendErrorMessage } from "../auth/auth-helpers.ts";
import { normalizeClientMobileNumber, registerSchema } from "../validations/auth.ts";

test("normalizeClientMobileNumber normalizes international numbers and rejects invalid ones", () => {
  assert.equal(normalizeClientMobileNumber("+1 (415) 555-0192"), "+14155550192");
  assert.equal(normalizeClientMobileNumber("0044 20 7946 0958"), "+442079460958");
  assert.equal(normalizeClientMobileNumber("4155550192"), null);
  assert.equal(normalizeClientMobileNumber("+1111111111"), null);
  assert.equal(normalizeClientMobileNumber("+123"), null);
});

test("registerSchema validates names, email, mobile, strong password, and password match", () => {
  const valid = registerSchema.safeParse({
    first_name: "Sarah",
    last_name: "Connor",
    email: "Sarah.Connor@BrandStudio.COM",
    mobile_number: "+1 (415) 555-0192",
    password: "StrongPassword!1",
    confirm_password: "StrongPassword!1",
  });
  assert.equal(valid.success, true);
  if (valid.success) {
    assert.equal(valid.data.email, "sarah.connor@brandstudio.com");
  }

  const mismatch = registerSchema.safeParse({
    first_name: "Sarah",
    last_name: "Connor",
    email: "sarah@brandstudio.com",
    mobile_number: "+14155550192",
    password: "StrongPassword!1",
    confirm_password: "OtherPassword!2",
  });
  assert.equal(mismatch.success, false);

  const weak = registerSchema.safeParse({
    first_name: "Sarah",
    last_name: "Connor",
    email: "sarah@brandstudio.com",
    mobile_number: "+14155550192",
    password: "weak",
    confirm_password: "weak",
  });
  assert.equal(weak.success, false);
});

test("extractBackendErrorMessage handles both string details and FastAPI Pydantic validation arrays", () => {
  assert.deepEqual(
    extractBackendErrorMessage({ detail: "An account with this email address already exists." }, "Fallback"),
    { detail: "An account with this email address already exists." },
  );

  assert.deepEqual(
    extractBackendErrorMessage(
      { detail: [{ msg: "Value error, Password and confirm password do not match." }] },
      "Fallback",
    ),
    { detail: "Password and confirm password do not match." },
  );
});

test("buildCookieOptions configures HttpOnly, SameSite=lax, and environment-appropriate Secure flag", () => {
  assert.deepEqual(buildCookieOptions(3600, false), {
    httpOnly: true,
    sameSite: "lax",
    secure: false,
    path: "/",
    maxAge: 3600,
  });
  assert.deepEqual(buildCookieOptions(3600, true).secure, true);
  assert.deepEqual(buildCookieOptions(3600, true).httpOnly, true);
});
