"use client";

import * as React from "react";
import Image from "next/image";

import { BrandMark } from "@/components/layout/sidebar";

interface AuthShellProps {
  title: string;
  subtitle?: string;
  bannerText?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}

export function AuthShell({
  title,
  subtitle = "GrowthDesk — Organic Growth, From Idea to Impact.",
  bannerText = "Organic Video Strategy · Creator Community · Brand Knowledge",
  children,
  footer,
}: AuthShellProps) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-[#f4f1ea] px-4 py-6 sm:px-6 sm:py-8 lg:px-10">
      <div className="w-full max-w-[1000px] overflow-hidden rounded-2xl border border-[#e5dfd3] bg-card shadow-[0_20px_50px_-20px_rgba(28,25,23,0.12)] lg:grid lg:grid-cols-12">
        {/* Mobile Top Botanical Accent / Desktop Right Panel */}
        <div className="relative h-32 w-full overflow-hidden bg-[#f2ede3] sm:h-44 lg:order-last lg:col-span-6 lg:h-auto lg:min-h-[620px] lg:rounded-l-[28px]">
          <Image
            src="/images/auth-monstera.jpg"
            alt="Botanical studio wall with organic monstera leaves"
            fill
            priority
            sizes="(max-width: 1024px) 100vw, 500px"
            className="object-cover object-right"
          />
          <div className="pointer-events-none absolute inset-x-4 bottom-4 hidden lg:block">
            <div className="inline-flex rounded-full border border-[#e5dfd3]/80 bg-[#faf8f4]/92 px-3.5 py-1.5 text-[11px] font-medium text-foreground shadow-2xs backdrop-blur-[2px]">
              {bannerText}
            </div>
          </div>
        </div>

        {/* Left Editorial Form Surface */}
        <main
          className={`flex flex-col ${footer ? "justify-between" : "justify-center"} px-6 py-7 sm:px-10 sm:py-9 lg:col-span-6 lg:px-12 lg:py-10`}
        >
          <div className="space-y-6">
            <BrandMark />

            <div className="space-y-1.5">
              <h1 className="font-editorial text-2xl font-normal tracking-tight text-foreground sm:text-3xl">
                {title}
              </h1>
              <p className="text-sm text-muted-foreground">{subtitle}</p>
            </div>

            {children}
          </div>

          {footer ? (
            <div className="mt-7 space-y-2 border-t border-border pt-4">{footer}</div>
          ) : null}
        </main>
      </div>
    </div>
  );
}

