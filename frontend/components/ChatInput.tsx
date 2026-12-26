"use client";

import { useRef, useEffect } from "react";
import { Send } from "lucide-react";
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
    el.style.height = "auto";
    el.style.height = `${Math.min(Math.max(el.scrollHeight, 56), 180)}px`;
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

  const sessionLabel =
    authStatus === "ready"
      ? "Anonymous folio"
      : authStatus === "loading"
      ? "Preparing folio..."
      : "Stateless mode";

  return (
    <div
      className="shrink-0 w-full bg-stone-50 border-t border-stone-200 px-4 md:px-6 pt-3"
      style={{ paddingBottom: "max(0.75rem, env(safe-area-inset-bottom))" }}
    >
      <form
        onSubmit={handleFormSubmit}
        className="max-w-3xl mx-auto flex flex-col gap-2"
      >
        <div className="flex items-end gap-2">
          <textarea
            ref={textareaRef}
            data-testid="chat-input"
            aria-label="Write your message to Franz Kafka"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            maxLength={MAX_LENGTH}
            rows={1}
            placeholder="Write a note to Prague..."
            className="flex-1 min-w-0 min-h-14 max-h-44 rounded-sm border border-stone-300 bg-white px-3.5 py-3 text-base text-stone-900 placeholder:text-stone-500 resize-none leading-relaxed focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:border-red-800"
          />
          <button
            type="submit"
            data-testid="chat-submit"
            aria-label="Send message"
            disabled={!input.trim() || isLoading}
            className="min-h-11 min-w-11 px-4 rounded-sm bg-red-800 text-stone-50 inline-flex items-center justify-center gap-2 font-mono text-xs hover:bg-red-900 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50 disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
          >
            <Send className="size-4" aria-hidden="true" />
            <span className="hidden sm:inline">Send</span>
          </button>
        </div>

        <div className="flex items-center justify-between gap-2 font-mono text-xs text-stone-600">
          <span role="status" aria-live="polite">
            {isLoading ? "Drafting reply..." : "Ready"}
          </span>
          <div className="flex items-center gap-3 tabular-nums">
            <span>{sessionLabel}</span>
            <span>
              {input.length}/{MAX_LENGTH}
            </span>
          </div>
        </div>
      </form>
    </div>
  );
}
