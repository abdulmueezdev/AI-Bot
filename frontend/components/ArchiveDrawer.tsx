"use client";

import { useCallback, useEffect, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Tabs from "@radix-ui/react-tabs";
import { Trash2, X } from "lucide-react";
import {
  ApiError,
  deleteMemory,
  fetchMemories,
  type MemoryItem,
} from "@/lib/api";
import type { AuthState } from "@/lib/supabase";
import ForgetMemoryDialog from "@/components/ForgetMemoryDialog";

interface ArchiveDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultTab: "sources" | "memories";
  citations: string[];
  memoryHitsCount: number;
  auth: AuthState;
  refreshToken: () => Promise<string | null>;
}

function formatDate(value: string | null): string {
  if (!value) return "Undated";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "Undated";
  return parsed.toISOString().slice(0, 10);
}

export default function ArchiveDrawer({
  open,
  onOpenChange,
  defaultTab,
  citations,
  memoryHitsCount,
  auth,
  refreshToken,
}: ArchiveDrawerProps) {
  const [tab, setTab] = useState<"sources" | "memories">(defaultTab);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingForget, setPendingForget] = useState<MemoryItem | null>(null);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    if (open) {
      setTab(defaultTab);
    }
  }, [open, defaultTab]);

  const loadMemories = useCallback(async () => {
    if (auth.status !== "ready") return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchMemories(auth.accessToken, refreshToken);
      setMemories(res.memories);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.userMessage
          : "Could not load remembered facts."
      );
    } finally {
      setLoading(false);
    }
  }, [auth.accessToken, auth.status, refreshToken]);

  useEffect(() => {
    if (open && auth.status === "ready") {
      loadMemories();
    }
  }, [open, auth.status, loadMemories]);

  const handleConfirmForget = async (memory: MemoryItem) => {
    setDeleting(true);
    setError(null);
    try {
      await deleteMemory(memory.id, auth.accessToken, refreshToken);
      setMemories((prev) => prev.filter((item) => item.id !== memory.id));
      setPendingForget(null);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.userMessage
          : "Could not remove that remembered fact."
      );
      setPendingForget(null);
    } finally {
      setDeleting(false);
    }
  };

  return (
    <>
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-40 bg-stone-900/35 transition-opacity duration-200 ease-out motion-reduce:transition-none" />
          <Dialog.Content
            data-testid="archive-drawer"
            className="fixed right-0 top-0 z-40 h-dvh w-full max-w-md border-l border-stone-300 bg-stone-50 shadow-xl flex flex-col focus:outline-none transition-transform duration-200 ease-out motion-reduce:transition-none"
            style={{
              paddingTop: "env(safe-area-inset-top)",
              paddingBottom: "env(safe-area-inset-bottom)",
            }}
          >
            <div className="flex items-start justify-between gap-3 px-5 py-4 border-b border-stone-200">
              <div>
                <Dialog.Title className="font-display text-xl font-semibold text-stone-900 text-balance">
                  Archive & Memory
                </Dialog.Title>
                <Dialog.Description className="text-xs font-mono text-stone-600 mt-0.5 tabular-nums">
                  Pre-1924 citations and your private recall
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close archive drawer"
                  className="size-11 shrink-0 inline-flex items-center justify-center rounded-sm border border-stone-300 bg-white text-stone-700 hover:bg-stone-100 hover:text-stone-900 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              </Dialog.Close>
            </div>

            <Tabs.Root
              value={tab}
              onValueChange={(value) => setTab(value as "sources" | "memories")}
              className="flex-1 flex flex-col min-h-0"
            >
              <Tabs.List
                aria-label="Archive sections"
                className="flex border-b border-stone-200 px-5 gap-2"
              >
                <Tabs.Trigger
                  value="sources"
                  data-testid="tab-sources"
                  className="min-h-11 px-2 font-mono text-xs border-b-2 border-transparent text-stone-600 hover:text-stone-900 data-[state=active]:border-red-800 data-[state=active]:text-stone-900 tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-inset"
                >
                  Sources ({citations.length})
                </Tabs.Trigger>
                <Tabs.Trigger
                  value="memories"
                  data-testid="tab-memories"
                  className="min-h-11 px-2 font-mono text-xs border-b-2 border-transparent text-stone-600 hover:text-stone-900 data-[state=active]:border-red-800 data-[state=active]:text-stone-900 tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-inset"
                >
                  Remembered Facts ({memories.length})
                </Tabs.Trigger>
              </Tabs.List>

              <Tabs.Content
                value="sources"
                className="flex-1 overflow-y-auto px-5 py-4 focus-visible:outline-none"
              >
                {citations.length === 0 ? (
                  <p className="text-sm text-stone-600 text-pretty leading-relaxed">
                    No cited archival passages were attached to the active reply yet.
                    Send a letter to inspect the pre-1924 texts consulted.
                  </p>
                ) : (
                  <ol className="space-y-2.5">
                    {citations.map((filename, index) => (
                      <li
                        key={`${filename}-${index}`}
                        className="rounded-sm border border-stone-200 bg-white px-3.5 py-2.5 flex items-baseline gap-3"
                      >
                        <span className="font-mono text-xs text-stone-500 tabular-nums shrink-0">
                          {index + 1}.
                        </span>
                        <span className="font-mono text-xs text-stone-900 break-all">
                          {filename}
                        </span>
                      </li>
                    ))}
                  </ol>
                )}
              </Tabs.Content>

              <Tabs.Content
                value="memories"
                className="flex-1 overflow-y-auto px-5 py-4 focus-visible:outline-none"
              >
                {auth.status !== "ready" ? (
                  <p className="text-sm text-stone-700 text-pretty leading-relaxed">
                    Private recall is inactive in stateless mode. Configure Supabase
                    anonymous authentication to keep remembered facts across letters.
                  </p>
                ) : (
                  <div className="space-y-4">
                    <div className="flex items-center justify-between text-xs font-mono text-stone-600 border-b border-stone-200 pb-2 tabular-nums">
                      <span>{memoryHitsCount} recalled in active reply</span>
                      <span>{memories.length} stored</span>
                    </div>

                    {error ? (
                      <div
                        role="alert"
                        className="rounded-sm border border-red-800/30 bg-red-50 px-3 py-2 text-xs text-red-900 flex items-center justify-between gap-2"
                      >
                        <span>{error}</span>
                        <button
                          type="button"
                          onClick={loadMemories}
                          className="min-h-11 px-2 underline shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800"
                        >
                          Retry
                        </button>
                      </div>
                    ) : null}

                    {loading ? (
                      <div aria-busy="true" className="space-y-2.5">
                        <div className="h-16 rounded-sm bg-stone-200/70" />
                        <div className="h-16 rounded-sm bg-stone-200/70" />
                      </div>
                    ) : memories.length === 0 ? (
                      <p className="text-sm text-stone-600 text-pretty leading-relaxed">
                        No private facts are stored for this folio yet.
                      </p>
                    ) : (
                      <ul className="space-y-2.5">
                        {memories.map((item) => (
                          <li
                            key={item.id}
                            data-testid="memory-item"
                            className="rounded-sm border border-stone-200 bg-white px-3.5 py-3 flex flex-col gap-2"
                          >
                            <p className="text-sm text-stone-900 leading-relaxed text-pretty">
                              {item.content}
                            </p>
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-xs text-stone-500 tabular-nums">
                                {formatDate(item.valid_from)} · {Math.round(item.confidence * 100)}%
                              </span>
                              <button
                                type="button"
                                data-testid="forget-memory-button"
                                aria-label={`Forget memory: ${item.content}`}
                                onClick={() => setPendingForget(item)}
                                className="inline-flex items-center gap-1.5 min-h-11 px-2.5 rounded-sm border border-stone-300 bg-white font-mono text-xs text-red-900 hover:bg-red-50 hover:border-red-800/40 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800"
                              >
                                <Trash2 className="size-3.5" aria-hidden="true" />
                                <span>Forget</span>
                              </button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </Tabs.Content>
            </Tabs.Root>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      <ForgetMemoryDialog
        memory={pendingForget}
        deleting={deleting}
        onCancel={() => setPendingForget(null)}
        onConfirm={handleConfirmForget}
      />
    </>
  );
}
