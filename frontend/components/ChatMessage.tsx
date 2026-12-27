"use client";

import { AlertCircle, RotateCw } from "lucide-react";
import { useStreamParser } from "@/hooks/useStreamParser";
import type { ChatMessageItem } from "@/hooks/useKafkaChat";
import DialecticSpark from "@/components/effects/DialecticSpark";
import FeedbackControls from "@/components/FeedbackControls";

interface ChatMessageProps {
  message: ChatMessageItem;
  canSubmitFeedback: boolean;
  onRate: (id: string, rating: "up" | "down") => void;
  onRetry: (id: string) => void;
  onOpenSources: (id: string) => void;
}

export default function ChatMessage({
  message,
  canSubmitFeedback,
  onRate,
  onRetry,
  onOpenSources,
}: ChatMessageProps) {
  const isAssistant = message.role === "assistant";
  const { elements, hasDialecticSpark } = useStreamParser(
    isAssistant ? message.content : ""
  );

  if (!isAssistant) {
    return (
      <article className="flex justify-end w-full pr-2 md:pr-4">
        <div className="bg-brutal-text text-brutal-bg font-mono text-sm md:text-lg py-3 px-4 md:py-4 md:px-6 w-fit max-w-[88%] md:max-w-xl border-4 md:border-8 border-brutal-accent shadow-[-6px_6px_0_0_#1a0101] md:shadow-[-16px_16px_0_0_#1a0101] transform rotate-1 break-words whitespace-pre-wrap">
          {message.content}
        </div>
      </article>
    );
  }

  const showCursor = Boolean(message.isStreaming);
  const showControls = Boolean(
    !message.isStreaming && message.messageId && message.content
  );

  return (
    <article
      data-testid="assistant-message"
      data-message-id={message.messageId || undefined}
      className="flex items-start w-full max-w-2xl mr-auto relative pl-8 md:pl-14"
    >
      <div
        aria-hidden="true"
        className="absolute left-0 md:left-1 -top-2 md:-top-4 text-6xl md:text-8xl font-black text-brutal-accent opacity-20 z-0 transform -rotate-12 select-none pointer-events-none"
      >
        K.
      </div>

      <div className="w-full min-w-0 font-headline-lg font-black text-lg md:text-2xl text-brutal-text leading-snug tracking-normal break-words z-10 relative mt-1">
        <DialecticSpark isActive={hasDialecticSpark} />

        {message.content ? (
          <div className="whitespace-pre-wrap">
            {elements}
            {showCursor ? (
              <span aria-hidden="true" className="blinking-cursor ml-1">
                ▌
              </span>
            ) : null}
          </div>
        ) : showCursor ? (
          <div role="status" aria-live="polite" className="flex items-center gap-2">
            <span className="font-mono text-xs md:text-sm text-outline uppercase tracking-widest">
              System: Processing...
            </span>
            <span aria-hidden="true" className="blinking-cursor text-2xl md:text-4xl leading-none">
              ▌
            </span>
          </div>
        ) : null}

        {message.truncated && !message.error ? (
          <p
            role="status"
            data-testid="message-truncated-note"
            className="mt-3 font-mono font-normal text-xs text-outline border-l-2 border-outline pl-3"
          >
            Reply reached the length ceiling before finishing. Ask Kafka to continue if needed.
          </p>
        ) : null}

        {message.error ? (
          <div
            role="alert"
            data-testid="message-error-banner"
            className="mt-4 bg-brutal-accent border-2 border-error px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3 font-mono font-normal text-xs md:text-sm text-brutal-text shadow-[4px_4px_0_0_#1a0101]"
          >
            <div className="flex items-start gap-2">
              <AlertCircle className="size-4 shrink-0 mt-0.5 text-error" aria-hidden="true" />
              <span>{message.error.userMessage}</span>
            </div>
            {message.error.retryable ? (
              <button
                type="button"
                data-testid="retry-message-button"
                onClick={() => onRetry(message.id)}
                className="inline-flex items-center justify-center gap-1.5 min-h-11 px-4 shrink-0 bg-brutal-text text-brutal-bg border-2 border-brutal-bg font-bold uppercase tracking-widest hover:bg-error hover:text-brutal-accent transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text"
              >
                <RotateCw className="size-3.5" aria-hidden="true" />
                <span>Retry</span>
              </button>
            ) : null}
          </div>
        ) : null}

        {showControls ? (
          <FeedbackControls
            rating={message.rating}
            pending={message.feedbackPending}
            error={message.feedbackError}
            citationsCount={message.citations.length}
            memoryHitsCount={message.memoryHitsCount}
            canSubmitFeedback={canSubmitFeedback}
            onRate={(rating) => onRate(message.id, rating)}
            onOpenSources={() => onOpenSources(message.id)}
          />
        ) : null}
      </div>
    </article>
  );
}
