"use client";

import { useEffect, useRef, useState } from "react";
import ArchiveDrawer from "@/components/ArchiveDrawer";
import ChatHeader from "@/components/ChatHeader";
import ChatInput from "@/components/ChatInput";
import ChatMessage from "@/components/ChatMessage";
import EmptyState from "@/components/EmptyState";
import { useKafkaChat } from "@/hooks/useKafkaChat";

export default function Home() {
  const {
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
  } = useKafkaChat();

  const [input, setInput] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState<"sources" | "memories">("sources");
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "auto" });
  }, [messages.length, isStreaming]);

  const handleSubmit = async () => {
    const text = input.trim();
    if (!text || isStreaming) return;
    setInput("");
    await sendPrompt(text);
  };

  const handleOpenSources = (messageId: string) => {
    setActiveDrawerMessageId(messageId);
    setDrawerTab("sources");
    setDrawerOpen(true);
  };

  const handleOpenArchive = () => {
    setDrawerTab("memories");
    setDrawerOpen(true);
  };

  const citations = activeDrawerMessage?.citations || [];
  const memoryHitsCount = activeDrawerMessage?.memoryHitsCount || 0;
  const archiveBadgeCount = citations.length + memoryHitsCount;

  return (
    <div className="flex flex-col h-dvh w-full bg-stone-50 text-stone-900">
      <ChatHeader
        onOpenArchive={handleOpenArchive}
        onClear={clearConversation}
        archiveBadgeCount={archiveBadgeCount}
        hasMessages={messages.length > 0}
      />

      <main className="flex-1 min-h-0 overflow-y-auto px-4 md:px-6">
        <div className="max-w-3xl mx-auto py-6 md:py-8 flex flex-col gap-6">
          {messages.length === 0 ? (
            <EmptyState onSelectPrompt={sendPrompt} disabled={isStreaming} />
          ) : (
            messages.map((msg) => (
              <ChatMessage
                key={msg.id}
                message={msg}
                canSubmitFeedback={auth.status === "ready"}
                onRate={rateMessage}
                onRetry={retryMessage}
                onOpenSources={handleOpenSources}
              />
            ))
          )}
          <div ref={bottomRef} className="h-2 shrink-0" />
        </div>
      </main>

      <ChatInput
        input={input}
        setInput={setInput}
        onSubmit={handleSubmit}
        isLoading={isStreaming}
        authStatus={auth.status}
      />

      <ArchiveDrawer
        open={drawerOpen}
        onOpenChange={setDrawerOpen}
        defaultTab={drawerTab}
        citations={citations}
        memoryHitsCount={memoryHitsCount}
        auth={auth}
        refreshToken={refreshToken}
      />
    </div>
  );
}
