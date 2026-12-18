"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, CheckCircle2, Eye, EyeOff, UserPlus } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { AuthShell } from "@/components/auth/auth-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, authApi } from "@/lib/api/client";
import { registerSchema, type RegisterFormValues } from "@/lib/validations/auth";
import { useAuth } from "@/providers/auth-provider";

export default function SignupPage() {
  const router = useRouter();
  const { setSessionData } = useAuth();
  const [showPassword, setShowPassword] = React.useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = React.useState(false);
  const [isSuccess, setIsSuccess] = React.useState(false);
  const [serverError, setServerError] = React.useState<{
    message: string;
    isDuplicateEmail?: boolean;
  } | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: {
      first_name: "",
      last_name: "",
      email: "",
      mobile_number: "",
      password: "",
      confirm_password: "",
    },
  });

  const onSubmit = async (values: RegisterFormValues) => {
    setServerError(null);
    setIsSuccess(false);
    try {
      const session = await authApi.register(values);
      setSessionData({
        user: session.user,
        workspaces: session.workspaces,
        activeWorkspaceId: session.activeWorkspaceId,
      });
      setIsSuccess(true);
      toast.success(`Workspace created for ${session.user.full_name}.`);
      router.replace("/dashboard");
      router.refresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError({
          message: err.message,
          isDuplicateEmail: err.status === 409,
        });
      } else {
        setServerError({
          message: "Unable to create your account right now. Please try again shortly.",
        });
      }
    }
  };

  return (
    <AuthShell
      title="Get started now"
      subtitle="Create your own isolated GrowthDesk studio workspace."
      bannerText="Private Studio Workspace · Editorial Approvals · Brand Knowledge"
    >
      {isSuccess ? (
        <div
          role="status"
          className="flex items-start gap-2.5 rounded-lg border border-[#c3d7c7] bg-[#f2f7f3] p-3 text-xs text-primary"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <div className="space-y-0.5">
            <p className="font-medium">Account and workspace created</p>
            <p>Redirecting you into your GrowthDesk Studio...</p>
          </div>
        </div>
      ) : null}

      {serverError ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-[#e8c6c3] bg-[#fdf3f2] p-3 text-xs text-[#7f1d1d]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#a32920]" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-medium">{serverError.message}</p>
            {serverError.isDuplicateEmail ? (
              <p className="text-[#991b1b]">
                Already registered?{" "}
                <Link href="/login" className="font-semibold underline underline-offset-2">
                  Sign in with this email instead
                </Link>
                .
              </p>
            ) : null}
          </div>
        </div>
      ) : null}

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-3.5" noValidate>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="first_name">First name</Label>
            <Input
              id="first_name"
              type="text"
              autoComplete="given-name"
              placeholder="Sarah"
              className="h-10 rounded-lg"
              aria-invalid={Boolean(errors.first_name)}
              {...register("first_name")}
            />
            {errors.first_name ? (
              <p className="text-xs text-[#a32920]">{errors.first_name.message}</p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="last_name">Last name</Label>
            <Input
              id="last_name"
              type="text"
              autoComplete="family-name"
              placeholder="Connor"
              className="h-10 rounded-lg"
              aria-invalid={Boolean(errors.last_name)}
              {...register("last_name")}
            />
            {errors.last_name ? (
              <p className="text-xs text-[#a32920]">{errors.last_name.message}</p>
            ) : null}
          </div>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="signup_email">Email address</Label>
          <Input
            id="signup_email"
            type="email"
            autoComplete="email"
            placeholder="sarah@brandstudio.com"
            className="h-10 rounded-lg"
            aria-invalid={Boolean(errors.email)}
            {...register("email")}
          />
          {errors.email ? <p className="text-xs text-[#a32920]">{errors.email.message}</p> : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="mobile_number">Mobile number</Label>
          <Input
            id="mobile_number"
            type="tel"
            autoComplete="tel"
            placeholder="+1 415 555 0192"
            className="h-10 rounded-lg"
            aria-invalid={Boolean(errors.mobile_number)}
            {...register("mobile_number")}
          />
          {errors.mobile_number ? (
            <p className="text-xs text-[#a32920]">{errors.mobile_number.message}</p>
          ) : (
            <p className="text-[11px] text-muted-foreground">
              Include country code in international format (e.g. +1 415 555 0192).
            </p>
          )}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="signup_password">Password</Label>
          <div className="relative">
            <Input
              id="signup_password"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Min 8 chars (A-Z, a-z, 0-9, symbol)"
              className="h-10 rounded-lg pr-10"
              aria-invalid={Boolean(errors.password)}
              {...register("password")}
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-muted-foreground hover:text-foreground"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
          {errors.password ? (
            <p className="text-xs text-[#a32920]">{errors.password.message}</p>
          ) : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="confirm_password">Confirm password</Label>
          <div className="relative">
            <Input
              id="confirm_password"
              type={showConfirmPassword ? "text" : "password"}
              autoComplete="new-password"
              placeholder="Re-enter your password"
              className="h-10 rounded-lg pr-10"
              aria-invalid={Boolean(errors.confirm_password)}
              {...register("confirm_password")}
            />
            <button
              type="button"
              onClick={() => setShowConfirmPassword((prev) => !prev)}
              aria-label={showConfirmPassword ? "Hide confirm password" : "Show confirm password"}
              className="absolute inset-y-0 right-0 flex items-center px-3 text-muted-foreground hover:text-foreground"
            >
              {showConfirmPassword ? (
                <EyeOff className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Eye className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
          {errors.confirm_password ? (
            <p className="text-xs text-[#a32920]">{errors.confirm_password.message}</p>
          ) : null}
        </div>

        <Button
          type="submit"
          size="lg"
          className="mt-1 h-10 w-full rounded-lg"
          isLoading={isSubmitting}
        >
          <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
          Create Studio Account
        </Button>
      </form>

      <p className="text-center text-xs text-muted-foreground">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
          Sign in
        </Link>
      </p>
    </AuthShell>
  );
}
