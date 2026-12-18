import { AlertCircle, RefreshCw } from "lucide-react";

import { Button } from "@/components/ui/button";

interface ErrorStateProps {
  title?: string;
  message: string;
  setupHint?: string | null;
  onRetry?: () => void;
}

export function ErrorState({
  title = "Unable to load data",
  message,
  setupHint,
  onRetry,
}: ErrorStateProps) {
  return (
    <div
      role="alert"
      className="flex flex-col gap-3 rounded-lg border border-[#e8c6c3] bg-[#fdf3f2] p-4 text-sm text-[#7f1d1d] sm:flex-row sm:items-start sm:justify-between"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#a32920]" aria-hidden="true" />
        <div className="space-y-1">
          <p className="font-medium text-[#5c1414]">{title}</p>
          <p className="text-[#7f1d1d]">{message}</p>
          {setupHint ? (
            <p className="text-xs text-[#991b1b]">{setupHint}</p>
          ) : null}
        </div>
      </div>
      {onRetry ? (
        <Button type="button" variant="outline" size="sm" onClick={onRetry} className="shrink-0 bg-card">
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </Button>
      ) : null}
    </div>
  );
}
