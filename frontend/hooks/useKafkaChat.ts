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
  reconcileRefreshedAuth,
  refreshAnonymousSession,
  type AuthState,
  type RefreshedSession,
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
  truncated?: boolean;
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
  const inflightTurnRef = useRef<{ userId: string; assistantId: string } | null>(
    null
  );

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
    let candidate: RefreshedSession | null = fresh;
    if (!candidate) {
      const reAuth = await ensureAnonymousSession();
      if (reAuth.status === "ready") {
        candidate = { accessToken: reAuth.accessToken, userId: reAuth.userId };
      }
    }

    const { nextAuth, identityChanged } = reconcileRefreshedAuth(
      authRef.current,
      candidate
    );
    authRef.current = nextAuth;
    setAuth(nextAuth);

    if (identityChanged) {
      resetSessionId();
      setActiveDrawerMessageId(null);
      const turn = inflightTurnRef.current;
      if (turn) {
        setMessages((prev) =>
          prev
            .filter((item) => item.id === turn.userId || item.id === turn.assistantId)
            .map((item) =>
              item.id === turn.assistantId
                ? {
                    ...item,
                    messageId: undefined,
                    citations: [],
                    memoryHitsCount: 0,
                    rating: null,
                    feedbackError: null,
                    truncated: false,
                  }
                : item
            )
        );
      } else {
        setMessages([]);
      }
    }

    return nextAuth.accessToken;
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
        const result = await streamChat({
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
              ? {
                  ...item,
                  isStreaming: false,
                  truncated: result.truncated,
                  error: null,
                }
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
        if (inflightTurnRef.current?.assistantId === assistantLocalId) {
          inflightTurnRef.current = null;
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
      inflightTurnRef.current = {
        userId: userLocalId,
        assistantId: assistantLocalId,
      };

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
      const idx = messages.indexOf(target);
      const prevUser = idx > 0 ? messages[idx - 1] : null;
      inflightTurnRef.current = {
        userId: prevUser?.role === "user" ? prevUser.id : "",
        assistantId: assistantLocalId,
      };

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
                truncated: false,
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
