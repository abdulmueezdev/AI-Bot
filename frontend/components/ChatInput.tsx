"use client";

import { useRef, useEffect } from "react";
import type { AuthState } from "@/lib/supabase";

interface ChatInputProps {
  input: string;
  setInput: (value: string) => void;
  onSubmit: () => void;
  isLoading: boolean;
  authStatus: AuthState["status"];
}

const MAX_LENGTH = 2000;

export default function ChatInput({
  input,
  setInput,
  onSubmit,
  isLoading,
  authStatus,
}: ChatInputProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "80px";
    el.style.height = `${Math.min(el.scrollHeight, 240)}px`;
  }, [input]);

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (input.trim() && !isLoading) {
        onSubmit();
      }
    }
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (input.trim() && !isLoading) {
      onSubmit();
    }
  };

  const folioLabel =
    authStatus === "ready"
      ? "FOLIO: ACTIVE"
      : authStatus === "loading"
      ? "FOLIO: OPENING..."
      : "FOLIO: STATELESS";

  return (
    <div
      className="w-full max-w-full box-border bg-brutal-bg shrink-0 z-20 p-4 md:p-6 border-t-2 border-brutal-text md:border-none"
      style={{ paddingBottom: "max(1rem, env(safe-area-inset-bottom))" }}
    >
      <form
        onSubmit={handleFormSubmit}
        className="w-full flex flex-col relative max-w-5xl mx-auto box-border"
      >
        <div className="relative flex items-end w-full box-border">
          <textarea
            ref={textareaRef}
            data-testid="chat-input"
            aria-label="Write your message to Franz Kafka"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            maxLength={MAX_LENGTH}
            className="flex-1 w-full box-border bg-brutal-accent border-4 border-brutal-text text-brutal-text focus:border-error focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-error resize-none font-mono text-base md:text-lg p-4 pr-28 md:p-5 md:pr-36 min-h-[80px] max-h-[240px] overflow-y-auto leading-relaxed shadow-[4px_4px_0_0_#fff5e6] md:shadow-[8px_8px_0_0_#fff5e6] rounded-none placeholder:text-outline placeholder:uppercase"
            placeholder="ENTER YOUR DEFENSE..."
            rows={2}
          />
          <button
            type="submit"
            data-testid="chat-submit"
            aria-label="Send message"
            disabled={!input.trim() || isLoading}
            className="absolute right-3 bottom-3 md:right-4 md:bottom-4 min-h-11 min-w-11 bg-brutal-text text-brutal-bg font-mono font-bold px-4 md:px-6 py-2 uppercase tracking-widest hover:bg-error hover:text-brutal-accent transition-colors duration-200 border-2 border-brutal-bg disabled:opacity-50 disabled:cursor-not-allowed text-xs md:text-sm shrink-0 whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-error"
          >
            Submit
          </button>
        </div>

        <div className="mt-3 md:mt-4 flex flex-wrap items-center justify-between gap-2 w-full font-mono text-[10px] md:text-xs font-bold tracking-widest uppercase text-outline">
          <span role="status" aria-live="polite">
            {isLoading ? "SYSTEM: DRAFTING..." : "SYSTEM: READY"}
          </span>
          <div className="flex items-center gap-3 tabular-nums">
            <span>{folioLabel}</span>
            <span className="hidden sm:inline">PRESS ENTER TO SUBMIT</span>
          </div>
        </div>
      </form>
    </div>
  );
}
