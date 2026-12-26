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
    <div className="mt-4 pt-3 border-t-2 border-brutal-text/20 flex flex-col gap-2">
      <div className="flex flex-wrap items-center gap-2">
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
                "size-11 inline-flex items-center justify-center border-2 transition-colors duration-150",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-offset-2 focus-visible:ring-offset-brutal-bg",
                "disabled:opacity-60 disabled:cursor-not-allowed",
                rating === "up"
                  ? "border-brutal-text bg-brutal-text text-brutal-bg shadow-[2px_2px_0_0_#1a0101]"
                  : "border-brutal-text/70 bg-brutal-accent text-brutal-text hover:border-brutal-text hover:text-error"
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
                "size-11 inline-flex items-center justify-center border-2 transition-colors duration-150",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-offset-2 focus-visible:ring-offset-brutal-bg",
                "disabled:opacity-60 disabled:cursor-not-allowed",
                rating === "down"
                  ? "border-brutal-text bg-brutal-text text-brutal-bg shadow-[2px_2px_0_0_#1a0101]"
                  : "border-brutal-text/70 bg-brutal-accent text-brutal-text hover:border-brutal-text hover:text-error"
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
            "inline-flex items-center gap-2 min-h-11 px-3 border-2 border-brutal-text/70 bg-brutal-accent",
            "font-mono text-xs font-bold uppercase tracking-wider text-brutal-text hover:bg-brutal-text hover:text-brutal-bg tabular-nums",
            "transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-offset-2 focus-visible:ring-offset-brutal-bg"
          )}
        >
          <BookOpen className="size-3.5 shrink-0" aria-hidden="true" />
          <span>Sources ({citationsCount})</span>
        </button>

        {memoryHitsCount > 0 ? (
          <span className="font-mono text-xs text-outline px-1 tabular-nums uppercase">
            {memoryHitsCount} {memoryHitsCount === 1 ? "memory" : "memories"} recalled
          </span>
        ) : null}
      </div>

      {error ? (
        <p role="alert" className="font-mono text-xs text-error">
          {error}
        </p>
      ) : null}
    </div>
  );
}
