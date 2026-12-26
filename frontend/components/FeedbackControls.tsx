"use client";

import { BookOpen, ThumbsDown, ThumbsUp } from "lucide-react";
import { cn } from "@/lib/utils";

interface FeedbackControlsProps {
  rating: "up" | "down" | null;
  pending?: boolean;
  error?: string | null;
  citationsCount: number;
  memoryHitsCount: number;
  canSubmitFeedback: boolean;
  onRate: (rating: "up" | "down") => void;
  onOpenSources: () => void;
}

export default function FeedbackControls({
  rating,
  pending = false,
  error = null,
  citationsCount,
  memoryHitsCount,
  canSubmitFeedback,
  onRate,
  onOpenSources,
}: FeedbackControlsProps) {
  return (
    <div className="mt-3 pt-2 border-t border-stone-200/80 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-1.5">
        {canSubmitFeedback ? (
          <>
            <button
              type="button"
              data-testid="feedback-up"
              aria-label="Mark reply helpful"
              aria-pressed={rating === "up"}
              disabled={pending}
              onClick={() => onRate("up")}
              className={cn(
                "size-11 inline-flex items-center justify-center rounded-sm border",
                "transition-colors duration-150 ease-out motion-reduce:transition-none",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50",
                "disabled:opacity-60 disabled:cursor-not-allowed",
                rating === "up"
                  ? "border-red-800 bg-red-800 text-stone-50"
                  : "border-stone-300 bg-white text-stone-700 hover:bg-stone-100 hover:text-stone-900"
              )}
            >
              <ThumbsUp className="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              data-testid="feedback-down"
              aria-label="Mark reply unhelpful"
              aria-pressed={rating === "down"}
              disabled={pending}
              onClick={() => onRate("down")}
              className={cn(
                "size-11 inline-flex items-center justify-center rounded-sm border",
                "transition-colors duration-150 ease-out motion-reduce:transition-none",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50",
                "disabled:opacity-60 disabled:cursor-not-allowed",
                rating === "down"
                  ? "border-stone-900 bg-stone-900 text-stone-50"
                  : "border-stone-300 bg-white text-stone-700 hover:bg-stone-100 hover:text-stone-900"
              )}
            >
              <ThumbsDown className="size-4" aria-hidden="true" />
            </button>
          </>
        ) : null}

        <button
          type="button"
          data-testid="message-sources-button"
          onClick={onOpenSources}
          className={cn(
            "inline-flex items-center gap-1.5 min-h-11 px-3 rounded-sm border border-stone-300 bg-white",
            "font-mono text-xs text-stone-700 hover:bg-stone-100 hover:text-stone-900 tabular-nums",
            "transition-colors duration-150 ease-out motion-reduce:transition-none",
            "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50"
          )}
        >
          <BookOpen className="size-3.5 shrink-0" aria-hidden="true" />
          <span>Sources ({citationsCount})</span>
        </button>

        {memoryHitsCount > 0 ? (
          <span className="font-mono text-xs text-stone-600 px-2 tabular-nums">
            {memoryHitsCount} {memoryHitsCount === 1 ? "memory" : "memories"} recalled
          </span>
        ) : null}
      </div>

      {error ? (
        <p role="alert" className="font-mono text-xs text-red-900">
          {error}
        </p>
      ) : null}
    </div>
  );
}
