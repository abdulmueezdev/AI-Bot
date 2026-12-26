"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError,
  getSessionId,
  resetSessionId,
  streamChat,
  submitFeedback,
} from "@/lib/api";
import {
  ensureAnonymousSession,
  refreshAnonymousSession,
  type AuthState,
} from "@/lib/supabase";

export type ChatMessageItem = {
  id: string;
  role: "user" | "assistant";
  content: string;
  promptText?: string;
  messageId?: string;
  citations: string[];
  memoryHitsCount: number;
  rating: "up" | "down" | null;
  feedbackError?: string | null;
  feedbackPending?: boolean;
  isStreaming?: boolean;
  error?: ApiError | null;
};

export function useKafkaChat() {
  const [auth, setAuth] = useState<AuthState>({
    status: "loading",
    accessToken: null,
    userId: null,
  });
  const [messages, setMessages] = useState<ChatMessageItem[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [activeDrawerMessageId, setActiveDrawerMessageId] = useState<string | null>(
    null
  );
  const abortRef = useRef<AbortController | null>(null);
  const authRef = useRef<AuthState>(auth);

  useEffect(() => {
    authRef.current = auth;
  }, [auth]);

  useEffect(() => {
    let active = true;
    ensureAnonymousSession().then((nextAuth) => {
      if (active) setAuth(nextAuth);
    });
    return () => {
      active = false;
      abortRef.current?.abort();
    };
  }, []);

  const refreshToken = useCallback(async (): Promise<string | null> => {
    const fresh = await refreshAnonymousSession();
    if (fresh) {
      setAuth((prev) =>
        prev.userId
          ? { status: "ready", accessToken: fresh, userId: prev.userId }
          : prev
      );
      return fresh;
    }
    const reAuth = await ensureAnonymousSession();
    setAuth(reAuth);
    return reAuth.accessToken;
  }, []);

  const runStream = useCallback(
    async (assistantLocalId: string, promptText: string) => {
      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      setIsStreaming(true);

      const currentAuth =
        authRef.current.status === "loading"
          ? await ensureAnonymousSession()
          : authRef.current;

      if (authRef.current.status === "loading") {
        setAuth(currentAuth);
      }

      try {
        await streamChat({
          message: promptText,
          sessionId: getSessionId(),
          accessToken: currentAuth.accessToken,
          refreshToken,
          signal: controller.signal,
          onDelta: (delta) => {
            setMessages((prev) =>
              prev.map((item) =>
                item.id === assistantLocalId
                  ? {
                      ...item,
                      content: item.content + delta.token,
                      messageId: delta.message_id || item.messageId,
                      citations: delta.citations,
                      memoryHitsCount: delta.memory_hits_count,
                    }
                  : item
              )
            );
          },
        });

        setMessages((prev) =>
          prev.map((item) =>
            item.id === assistantLocalId
              ? { ...item, isStreaming: false, error: null }
              : item
          )
        );
      } catch (err) {
        const apiError =
          err instanceof ApiError
            ? err
            : new ApiError(
                0,
                "unknown",
                true,
                "An unexpected registry fault occurred. Try again in a moment."
              );

        setMessages((prev) =>
          prev.map((item) =>
            item.id === assistantLocalId
              ? { ...item, isStreaming: false, error: apiError }
              : item
          )
        );
      } finally {
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
        setIsStreaming(false);
      }
    },
    [refreshToken]
  );

  const sendPrompt = useCallback(
    async (rawText: string) => {
      const text = rawText.trim();
      if (!text || isStreaming) return;

      const userLocalId = crypto.randomUUID();
      const assistantLocalId = crypto.randomUUID();

      setMessages((prev) => [
        ...prev,
        {
          id: userLocalId,
          role: "user",
          content: text,
          citations: [],
          memoryHitsCount: 0,
          rating: null,
        },
        {
          id: assistantLocalId,
          role: "assistant",
          content: "",
          promptText: text,
          citations: [],
          memoryHitsCount: 0,
          rating: null,
          isStreaming: true,
          error: null,
        },
      ]);

      await runStream(assistantLocalId, text);
    },
    [isStreaming, runStream]
  );

  const retryMessage = useCallback(
    async (assistantLocalId: string) => {
      if (isStreaming) return;
      const target = messages.find((m) => m.id === assistantLocalId);
      if (!target || !target.promptText) return;

      setMessages((prev) =>
        prev.map((item) =>
          item.id === assistantLocalId
            ? {
                ...item,
                content: "",
                citations: [],
                memoryHitsCount: 0,
                messageId: undefined,
                rating: null,
                feedbackError: null,
                error: null,
                isStreaming: true,
              }
            : item
        )
      );

      await runStream(assistantLocalId, target.promptText);
    },
    [isStreaming, messages, runStream]
  );

  const rateMessage = useCallback(
    async (assistantLocalId: string, rating: "up" | "down") => {
      const target = messages.find((m) => m.id === assistantLocalId);
      if (!target || !target.messageId || target.feedbackPending) return;

      const previousRating = target.rating;
      setMessages((prev) =>
        prev.map((item) =>
          item.id === assistantLocalId
            ? { ...item, rating, feedbackError: null, feedbackPending: true }
            : item
        )
      );

      try {
        await submitFeedback({
          messageId: target.messageId,
          rating,
          accessToken: authRef.current.accessToken,
          refreshToken,
        });
        setMessages((prev) =>
          prev.map((item) =>
            item.id === assistantLocalId
              ? { ...item, feedbackPending: false }
              : item
          )
        );
      } catch (err) {
        const message =
          err instanceof ApiError
            ? err.userMessage
            : "Could not save your rating. Try again.";
        setMessages((prev) =>
          prev.map((item) =>
            item.id === assistantLocalId
              ? {
                  ...item,
                  rating: previousRating,
                  feedbackPending: false,
                  feedbackError: message,
                }
              : item
          )
        );
      }
    },
    [messages, refreshToken]
  );

  const clearConversation = useCallback(() => {
    abortRef.current?.abort();
    resetSessionId();
    setMessages([]);
    setActiveDrawerMessageId(null);
    setIsStreaming(false);
  }, []);

  const latestAssistant = [...messages]
    .reverse()
    .find((m) => m.role === "assistant" && (m.citations.length > 0 || m.memoryHitsCount > 0 || m.messageId));

  const activeDrawerMessage =
    messages.find((m) => m.id === activeDrawerMessageId) || latestAssistant || null;

  return {
    auth,
    messages,
    isStreaming,
    activeDrawerMessage,
    setActiveDrawerMessageId,
    sendPrompt,
    retryMessage,
    rateMessage,
    clearConversation,
    refreshToken,
  };
}
