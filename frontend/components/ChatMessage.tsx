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
      <article className="flex justify-end w-full">
        <div className="max-w-xl rounded-sm border border-stone-300 bg-white px-4 py-3 text-base text-stone-900 leading-relaxed text-pretty whitespace-pre-wrap">
          <p>{message.content}</p>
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
      className="flex flex-col w-full max-w-2xl mr-auto border-l-2 border-stone-300 pl-4 md:pl-5 py-1"
    >
      <div className="flex items-center gap-2 mb-1.5">
        <span className="font-mono text-xs text-stone-600">Franz Kafka</span>
        <DialecticSpark isActive={hasDialecticSpark} />
      </div>

      {message.content ? (
        <div className="text-base md:text-lg text-stone-900 leading-relaxed text-pretty whitespace-pre-wrap">
          {elements}
          {showCursor ? (
            <span
              aria-hidden="true"
              className="cursor-blink inline-block w-2 h-4 ml-1 align-middle bg-red-800"
            />
          ) : null}
        </div>
      ) : showCursor ? (
        <p className="font-mono text-xs text-stone-600" role="status" aria-live="polite">
          Drafting reply...
        </p>
      ) : null}

      {message.error ? (
        <div
          role="alert"
          data-testid="message-error-banner"
          className="mt-3 rounded-sm border border-red-800/30 bg-red-50 px-3 py-2.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-2 text-sm text-red-900 text-pretty">
            <AlertCircle className="size-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span>{message.error.userMessage}</span>
          </div>
          {message.error.retryable ? (
            <button
              type="button"
              data-testid="retry-message-button"
              onClick={() => onRetry(message.id)}
              className="inline-flex items-center justify-center gap-1.5 min-h-11 px-3 shrink-0 rounded-sm border border-red-800 bg-white font-mono text-xs text-red-900 hover:bg-red-800 hover:text-stone-50 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-red-50"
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
    </article>
  );
}
