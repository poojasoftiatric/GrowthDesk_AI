"use client";

import * as React from "react";
import { BarChart3 } from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { EmptyState } from "@/components/common/empty-state";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCompactNumber, formatCurrency, formatDate } from "@/lib/utils/format";
import type { DailyPerformancePoint } from "@/types/api";

interface PerformanceChartProps {
  points: DailyPerformancePoint[];
  reachTrackingAvailable: boolean;
}

type ChartMode = "traffic" | "financial";

export function PerformanceChart({ points, reachTrackingAvailable }: PerformanceChartProps) {
  const [mode, setMode] = React.useState<ChartMode>("traffic");

  const chartData = React.useMemo(
    () =>
      points.map((pt) => ({
        dateLabel: formatDate(pt.metric_date),
        rawDate: pt.metric_date,
        spend: Number(pt.spend) || 0,
        revenue: Number(pt.revenue) || 0,
        impressions: pt.impressions,
        clicks: pt.clicks,
        conversions: pt.conversions,
      })),
    [points],
  );

  return (
    <Card className="h-full min-w-0">
      <CardHeader className="flex flex-col gap-3 border-b border-border/70">
        <div>
          <CardTitle className="font-editorial text-lg font-normal">
            Attention &amp; Revenue Trend
          </CardTitle>
          <CardDescription>
            Last 30 days of tracked campaign activity.
            {!reachTrackingAvailable
              ? " Reach and video watch metrics are not yet connected."
              : ""}
          </CardDescription>
        </div>
        <div className="inline-flex self-start rounded-md border border-border bg-[#f4f0e8] p-0.5">
          <Button
            type="button"
            size="sm"
            variant={mode === "traffic" ? "default" : "ghost"}
            onClick={() => setMode("traffic")}
            className="h-7 px-2.5 text-xs"
          >
            Impressions &amp; Clicks
          </Button>
          <Button
            type="button"
            size="sm"
            variant={mode === "financial" ? "default" : "ghost"}
            onClick={() => setMode("financial")}
            className="h-7 px-2.5 text-xs"
          >
            Revenue &amp; Spend
          </Button>
        </div>
      </CardHeader>
      <CardContent className="pt-5">
        {chartData.length === 0 ? (
          <EmptyState
            icon={BarChart3}
            title="No tracked daily performance yet"
            description="Daily campaign activity will chart here once performance metrics are recorded for active campaigns."
          />
        ) : (
          <div className="space-y-3">
            <div className="flex items-center gap-5 text-xs text-muted-foreground">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#1b4332]" aria-hidden="true" />
                {mode === "traffic" ? "Impressions" : "Attributed Revenue"}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-[#b8502b]" aria-hidden="true" />
                {mode === "traffic" ? "Clicks" : "Campaign Spend"}
              </span>
            </div>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                  <defs>
                    <linearGradient id="gdForestFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#1b4332" stopOpacity={0.14} />
                      <stop offset="95%" stopColor="#1b4332" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="gdTerracottaFill" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#b8502b" stopOpacity={0.1} />
                      <stop offset="95%" stopColor="#b8502b" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e9e3d7" vertical={false} />
                  <XAxis
                    dataKey="dateLabel"
                    tick={{ fontSize: 11, fill: "#686056" }}
                    tickLine={false}
                    axisLine={{ stroke: "#e5dfd3" }}
                    minTickGap={24}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#686056" }}
                    tickLine={false}
                    axisLine={false}
                    width={54}
                    tickFormatter={(val: number) =>
                      mode === "financial" ? `$${formatCompactNumber(val)}` : formatCompactNumber(val)
                    }
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      borderColor: "#e5dfd3",
                      borderRadius: "0.5rem",
                      fontSize: "12px",
                      boxShadow: "0 4px 12px rgba(28, 25, 23, 0.08)",
                    }}
                    formatter={(value, name) => {
                      const numericVal = typeof value === "number" ? value : Number(value ?? 0);
                      if (mode === "financial") {
                        return [
                          formatCurrency(numericVal),
                          name === "revenue" ? "Attributed Revenue" : "Spend",
                        ];
                      }
                      return [
                        formatCompactNumber(numericVal),
                        name === "impressions" ? "Impressions" : "Clicks",
                      ];
                    }}
                  />
                  {mode === "financial" ? (
                    <>
                      <Area
                        type="monotone"
                        dataKey="revenue"
                        name="revenue"
                        stroke="#1b4332"
                        strokeWidth={2}
                        fill="url(#gdForestFill)"
                      />
                      <Area
                        type="monotone"
                        dataKey="spend"
                        name="spend"
                        stroke="#b8502b"
                        strokeWidth={1.75}
                        fill="url(#gdTerracottaFill)"
                      />
                    </>
                  ) : (
                    <>
                      <Area
                        type="monotone"
                        dataKey="impressions"
                        name="impressions"
                        stroke="#1b4332"
                        strokeWidth={2}
                        fill="url(#gdForestFill)"
                      />
                      <Area
                        type="monotone"
                        dataKey="clicks"
                        name="clicks"
                        stroke="#b8502b"
                        strokeWidth={1.75}
                        fill="url(#gdTerracottaFill)"
                      />
                    </>
                  )}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
