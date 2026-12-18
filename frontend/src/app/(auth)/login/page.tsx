"use client";

import * as React from "react";
import { Suspense } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, CheckCircle2, Eye, EyeOff, Lock } from "lucide-react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { AuthShell } from "@/components/auth/auth-shell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError, authApi, systemApi } from "@/lib/api/client";
import { loginSchema, type LoginFormValues } from "@/lib/validations/auth";
import { useAuth } from "@/providers/auth-provider";

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { setSessionData } = useAuth();
  const [showPassword, setShowPassword] = React.useState(false);
  const [serverError, setServerError] = React.useState<{
    message: string;
    setupHint?: string | null;
  } | null>(null);
  const [isBootstrapping, setIsBootstrapping] = React.useState(false);

  const capabilitiesQuery = useQuery({
    queryKey: ["system-capabilities-login"],
    queryFn: ({ signal }) => systemApi.getCapabilities(false, signal),
    staleTime: 60_000,
  });

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setServerError(null);
    try {
      const session = await authApi.login(values.email, values.password);
      setSessionData({
        user: session.user,
        workspaces: session.workspaces,
        activeWorkspaceId: session.activeWorkspaceId,
      });
      toast.success(`Welcome back, ${session.user.full_name}`);
      const nextParam = searchParams.get("next");
      const safeNext = nextParam && nextParam.startsWith("/") ? nextParam : "/dashboard";
      router.replace(safeNext);
      router.refresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError({ message: err.message, setupHint: err.setupHint });
      } else {
        setServerError({
          message: "Unable to complete sign-in right now. Please try again shortly.",
        });
      }
    }
  };

  const handleBootstrapDemo = async () => {
    setServerError(null);
    setIsBootstrapping(true);
    try {
      await authApi.bootstrapDemo();
      toast.success("Demo workspace is initialized and ready for sign-in.");
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Unable to initialize demo workspace.";
      toast.error(msg);
      setServerError({ message: msg });
    } finally {
      setIsBootstrapping(false);
    }
  };

  return (
    <AuthShell title="Welcome back">
      {serverError ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-lg border border-[#e8c6c3] bg-[#fdf3f2] p-3 text-xs text-[#7f1d1d]"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#a32920]" aria-hidden="true" />
          <div className="space-y-1">
            <p className="font-medium">{serverError.message}</p>
            {serverError.setupHint ? (
              <p className="text-[#991b1b]">{serverError.setupHint}</p>
            ) : null}
          </div>
        </div>
      ) : null}

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
        <div className="space-y-1.5">
          <Label htmlFor="email">Email address</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="Enter your work email"
            className="h-10 rounded-lg"
            aria-invalid={Boolean(errors.email)}
            {...register("email")}
          />
          {errors.email ? <p className="text-xs text-[#a32920]">{errors.email.message}</p> : null}
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="password">Password</Label>
          <div className="relative">
            <Input
              id="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              placeholder="Enter your password"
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

        <Button type="submit" size="lg" className="mt-1 h-10 w-full rounded-lg" isLoading={isSubmitting}>
          <Lock className="h-3.5 w-3.5" aria-hidden="true" />
          Sign in to Studio
        </Button>
      </form>

      <p className="text-center text-xs text-muted-foreground">
        New to GrowthDesk?{" "}
        <Link
          href="/signup"
          className="font-medium text-primary underline-offset-4 hover:underline"
        >
          Create an account
        </Link>
      </p>

      {capabilitiesQuery.data?.demo_mode_active ? (
        <div className="space-y-3 pt-1">
          <div className="relative flex items-center justify-center">
            <div className="w-full border-t border-border" />
            <span className="bg-card px-2.5 text-[11px] font-medium text-muted-foreground">or</span>
            <div className="w-full border-t border-border" />
          </div>

          <Button
            type="button"
            variant="outline"
            className="h-10 w-full rounded-lg"
            isLoading={isBootstrapping}
            onClick={() => void handleBootstrapDemo()}
          >
            <CheckCircle2 className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
            Initialize Demo Workspace
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            Prepares sample campaigns, creators, and creative drafts without overwriting existing
            records.
          </p>
        </div>
      ) : null}
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#f4f1ea] text-sm text-muted-foreground">
          Loading studio sign-in...
        </div>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
