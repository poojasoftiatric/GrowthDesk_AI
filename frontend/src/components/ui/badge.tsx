import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils/cn";

const badgeVariants = cva(
  "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium whitespace-nowrap transition-colors",
  {
    variants: {
      variant: {
        default: "border-[#c3d7c7] bg-[#edf4ee] text-[#1b4332]",
        neutral: "border-[#e2dcd0] bg-[#f5f2eb] text-[#575048]",
        info: "border-[#c5d7de] bg-[#f0f5f7] text-[#244e5e]",
        success: "border-[#c2d9c6] bg-[#eef6ef] text-[#1e5631]",
        warning: "border-[#ecd0ba] bg-[#fdf5ed] text-[#9a4616]",
        danger: "border-[#e8c6c3] bg-[#fdf2f1] text-[#991b1b]",
        outline: "border-border bg-card text-[#575048]",
      },
    },
    defaultVariants: {
      variant: "neutral",
    },
  },
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
