import { Badge } from "@/components/ui/badge";

interface DataOriginBadgeProps {
  origin: "demo_seed" | "user_created" | string;
}

export function DataOriginBadge({ origin }: DataOriginBadgeProps) {
  if (origin === "demo_seed") {
    return (
      <Badge variant="outline" className="text-[11px] font-normal text-muted-foreground">
        Demo seed
      </Badge>
    );
  }
  return (
    <Badge variant="default" className="text-[11px] font-normal">
      Team record
    </Badge>
  );
}
