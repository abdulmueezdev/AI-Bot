"use client";

import { Archive, RotateCcw } from "lucide-react";
import { cn } from "@/lib/utils";

interface ChatHeaderProps {
  onOpenArchive: () => void;
  onClear: () => void;
  archiveBadgeCount: number;
  hasMessages: boolean;
}

export default function ChatHeader({
  onOpenArchive,
  onClear,
  archiveBadgeCount,
  hasMessages,
}: ChatHeaderProps) {
  return (
    <header
      className="shrink-0 z-10 w-full bg-stone-50 border-b border-stone-200 px-4 md:px-6 py-3"
      style={{ paddingTop: "max(0.75rem, env(safe-area-inset-top))" }}
    >
      <div className="max-w-3xl mx-auto flex items-center justify-between gap-3">
        <div className="flex items-center gap-3 min-w-0">
          <div
            aria-hidden="true"
            className="size-10 shrink-0 rounded-sm bg-stone-900 text-stone-50 flex items-center justify-center font-display font-bold text-lg select-none"
          >
            K.
          </div>
          <div className="min-w-0">
            <h1 className="font-display font-semibold text-xl md:text-2xl text-stone-900 leading-tight text-balance truncate">
              Franz Kafka
            </h1>
            <p className="font-mono text-xs text-stone-600 leading-none mt-0.5 tabular-nums">
              Prague, 1924
            </p>
          </div>
        </div>

        <nav aria-label="Correspondence actions" className="flex items-center gap-1.5 shrink-0">
          <button
            type="button"
            data-testid="open-archive-drawer"
            onClick={onOpenArchive}
            className={cn(
              "inline-flex items-center gap-2 min-h-11 px-3 rounded-sm border border-stone-300 bg-white",
              "font-mono text-xs text-stone-800 hover:bg-stone-100",
              "transition-colors duration-150 ease-out motion-reduce:transition-none",
              "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50"
            )}
          >
            <Archive className="size-4 shrink-0" aria-hidden="true" />
            <span>Archive</span>
            {archiveBadgeCount > 0 ? (
              <span className="inline-flex items-center justify-center min-w-5 px-1.5 py-0.5 rounded-sm bg-red-800 text-stone-50 text-[11px] leading-none tabular-nums">
                {archiveBadgeCount}
              </span>
            ) : null}
          </button>

          {hasMessages ? (
            <button
              type="button"
              data-testid="clear-conversation"
              onClick={onClear}
              aria-label="Start a new letter"
              className={cn(
                "inline-flex items-center gap-1.5 min-h-11 px-3 rounded-sm border border-transparent",
                "font-mono text-xs text-stone-700 hover:text-stone-900 hover:bg-stone-100",
                "transition-colors duration-150 ease-out motion-reduce:transition-none",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50"
              )}
            >
              <RotateCcw className="size-4 shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline">New letter</span>
            </button>
          ) : null}
        </nav>
      </div>
    </header>
  );
}
