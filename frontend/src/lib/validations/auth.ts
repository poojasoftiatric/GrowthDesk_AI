import { z } from "zod";

const MOBILE_ALLOWED_REGEX = /^[+\d\s().-]+$/;
const E164_MOBILE_REGEX = /^\+[1-9]\d{7,14}$/;

export function normalizeClientMobileNumber(value: string): string | null {
  let raw = value.trim();
  if (!raw || !MOBILE_ALLOWED_REGEX.test(raw)) return null;
  if (raw.startsWith("00")) {
    raw = `+${raw.slice(2)}`;
  }
  if (raw.slice(1).includes("+")) return null;
  const compact = raw.replace(/[\s().-]+/g, "");
  if (!E164_MOBILE_REGEX.test(compact)) return null;
  const digits = compact.slice(1);
  if (new Set(digits).size === 1) return null;
  return compact;
}

export const loginSchema = z.object({
  email: z.string().trim().email("Enter a valid email address."),
  password: z.string().min(6, "Password must be at least 6 characters.").max(128),
});

export const registerSchema = z
  .object({
    first_name: z
      .string()
      .trim()
      .min(1, "First name is required.")
      .max(80, "First name must be 80 characters or fewer.")
      .refine((v) => /[A-Za-zÀ-ÖØ-öø-ÿ]/.test(v), "First name must include letters."),
    last_name: z
      .string()
      .trim()
      .min(1, "Last name is required.")
      .max(80, "Last name must be 80 characters or fewer.")
      .refine((v) => /[A-Za-zÀ-ÖØ-öø-ÿ]/.test(v), "Last name must include letters."),
    email: z.string().trim().email("Enter a valid email address.").transform((v) => v.toLowerCase()),
    mobile_number: z
      .string()
      .trim()
      .min(8, "Enter a mobile number with country code (e.g. +14155550192).")
      .max(32, "Mobile number is too long.")
      .refine(
        (v) => normalizeClientMobileNumber(v) !== null,
        "Include a country code starting with '+' and 8 to 15 digits (e.g. +1 415 555 0192).",
      ),
    password: z
      .string()
      .min(8, "Password must be at least 8 characters.")
      .max(128, "Password must not exceed 128 characters.")
      .refine((v) => /[A-Z]/.test(v), "Include at least one uppercase letter.")
      .refine((v) => /[a-z]/.test(v), "Include at least one lowercase letter.")
      .refine((v) => /\d/.test(v), "Include at least one number.")
      .refine(
        (v) => /[^A-Za-z0-9\s]/.test(v),
        "Include at least one special character (e.g. !@#$%).",
      ),
    confirm_password: z
      .string()
      .min(8, "Confirm your password.")
      .max(128, "Confirm password must not exceed 128 characters."),
  })
  .refine((data) => data.password === data.confirm_password, {
    message: "Passwords do not match.",
    path: ["confirm_password"],
  });

export type LoginFormValues = z.infer<typeof loginSchema>;
export type RegisterFormValues = z.infer<typeof registerSchema>;
