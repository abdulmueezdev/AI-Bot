"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Tabs from "@radix-ui/react-tabs";
import { Trash2, X } from "lucide-react";
import {
  ApiError,
  deleteMemory,
  fetchMemories,
  type MemoryItem,
} from "@/lib/api";
import {
  canAutoLoad,
  createMemoryLoadGuard,
  onDrawerClosed,
  onLoadFailure,
  onLoadStart,
  onLoadSuccess,
  syncGuardIdentity,
} from "@/lib/memoryLoadGuard";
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
  const authRef = useRef(auth);
  const guardRef = useRef(createMemoryLoadGuard(auth.userId));

  useEffect(() => {
    authRef.current = auth;
  }, [auth]);

  useEffect(() => {
    const synced = syncGuardIdentity(guardRef.current, auth.userId);
    guardRef.current = synced.state;
    if (synced.identityChanged) {
      setMemories([]);
      setPendingForget(null);
      setError(null);
    }
  }, [auth.userId]);

  useEffect(() => {
    if (open) {
      setTab(defaultTab);
    }
  }, [open, defaultTab]);

  const loadMemories = useCallback(
    async (manual = false) => {
      const currentAuth = authRef.current;
      if (currentAuth.status !== "ready") return;
      const requestUserId = currentAuth.userId;

      guardRef.current = onLoadStart(guardRef.current, manual);
      setLoading(true);
      setError(null);
      try {
        const res = await fetchMemories(currentAuth.accessToken, refreshToken);
        if (authRef.current.userId !== requestUserId) return;
        guardRef.current = onLoadSuccess(guardRef.current);
        setMemories(res.memories);
      } catch (err) {
        if (authRef.current.userId !== requestUserId) return;
        const isAuthError =
          err instanceof ApiError &&
          (err.status === 401 || err.code === "auth_expired");
        guardRef.current = onLoadFailure(guardRef.current, isAuthError);
        setError(
          err instanceof ApiError
            ? err.userMessage
            : "Could not load remembered facts."
        );
      } finally {
        if (authRef.current.userId === requestUserId) {
          setLoading(false);
        }
      }
    },
    [refreshToken]
  );

  // Depend on status/userId only so token refreshes never re-trigger fetches.
  useEffect(() => {
    if (!open) {
      guardRef.current = onDrawerClosed(guardRef.current);
      return;
    }
    if (canAutoLoad(guardRef.current, open, auth.status === "ready")) {
      void loadMemories(false);
    }
  }, [open, auth.status, auth.userId, loadMemories]);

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
          <Dialog.Overlay className="fixed inset-0 z-40 bg-brutal-accent/70 transition-opacity duration-200 ease-out motion-reduce:transition-none" />
          <Dialog.Content
            data-testid="archive-drawer"
            className="fixed right-0 top-0 z-40 h-dvh w-full max-w-md border-l-4 border-brutal-text bg-brutal-bg shadow-[-8px_0_0_0_#1a0101] flex flex-col focus:outline-none transition-transform duration-200 ease-out motion-reduce:transition-none"
            style={{
              paddingTop: "env(safe-area-inset-top)",
              paddingBottom: "env(safe-area-inset-bottom)",
            }}
          >
            <div className="flex items-start justify-between gap-3 px-5 py-4 border-b-2 border-brutal-text/40 bg-brutal-accent">
              <div>
                <Dialog.Title className="font-headline-lg text-2xl font-black text-brutal-text uppercase tracking-tight">
                  Archive & Memory
                </Dialog.Title>
                <Dialog.Description className="text-xs font-mono text-outline mt-1 uppercase tracking-wider">
                  Pre-1924 citations and private recall
                </Dialog.Description>
              </div>
              <Dialog.Close asChild>
                <button
                  type="button"
                  aria-label="Close archive drawer"
                  className="size-11 shrink-0 inline-flex items-center justify-center border-2 border-brutal-text bg-brutal-bg text-brutal-text hover:bg-brutal-text hover:text-brutal-bg transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text"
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
                className="flex border-b-2 border-brutal-text/40 px-5 gap-3 bg-brutal-accent/60"
              >
                <Tabs.Trigger
                  value="sources"
                  data-testid="tab-sources"
                  className="min-h-11 px-2 font-mono text-xs font-bold uppercase tracking-wider border-b-4 border-transparent text-outline hover:text-brutal-text data-[state=active]:border-brutal-text data-[state=active]:text-brutal-text tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-inset"
                >
                  Sources ({citations.length})
                </Tabs.Trigger>
                <Tabs.Trigger
                  value="memories"
                  data-testid="tab-memories"
                  className="min-h-11 px-2 font-mono text-xs font-bold uppercase tracking-wider border-b-4 border-transparent text-outline hover:text-brutal-text data-[state=active]:border-brutal-text data-[state=active]:text-brutal-text tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-inset"
                >
                  Remembered Facts ({memories.length})
                </Tabs.Trigger>
              </Tabs.List>

              <Tabs.Content
                value="sources"
                className="flex-1 overflow-y-auto px-5 py-4 focus-visible:outline-none"
              >
                {citations.length === 0 ? (
                  <p className="font-mono text-xs md:text-sm text-outline leading-relaxed">
                    No cited archival passages were attached to the active reply yet.
                    Send a letter to inspect the pre-1924 texts consulted.
                  </p>
                ) : (
                  <ol className="space-y-3">
                    {citations.map((filename, index) => (
                      <li
                        key={`${filename}-${index}`}
                        className="border-2 border-brutal-text/60 bg-brutal-accent px-3.5 py-2.5 flex items-baseline gap-3 shadow-[3px_3px_0_0_#1a0101]"
                      >
                        <span className="font-mono text-xs font-bold text-outline tabular-nums shrink-0">
                          {index + 1}.
                        </span>
                        <span className="font-mono text-xs text-brutal-text break-all">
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
                  <p className="font-mono text-xs md:text-sm text-outline leading-relaxed">
                    Private recall is inactive in stateless mode. Enable Supabase
                    anonymous sign-ins to retain remembered facts across letters.
                  </p>
                ) : (
                  <div className="space-y-4">
                    <div className="flex items-center justify-between text-xs font-mono font-bold uppercase text-outline border-b-2 border-brutal-text/20 pb-2 tabular-nums">
                      <span>{memoryHitsCount} recalled in active reply</span>
                      <span>{memories.length} stored</span>
                    </div>

                    {error ? (
                      <div
                        role="alert"
                        className="border-2 border-error bg-brutal-accent px-3 py-2 font-mono text-xs text-error flex items-center justify-between gap-2"
                      >
                        <span>{error}</span>
                        <button
                          type="button"
                          onClick={() => void loadMemories(true)}
                          className="min-h-11 px-2 underline shrink-0 text-brutal-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text"
                        >
                          Retry
                        </button>
                      </div>
                    ) : null}

                    {loading ? (
                      <div aria-busy="true" className="space-y-3">
                        <div className="h-16 border-2 border-brutal-text/20 bg-brutal-accent/60" />
                        <div className="h-16 border-2 border-brutal-text/20 bg-brutal-accent/60" />
                      </div>
                    ) : memories.length === 0 ? (
                      <p className="font-mono text-xs md:text-sm text-outline leading-relaxed">
                        No private facts are stored for this folio yet.
                      </p>
                    ) : (
                      <ul className="space-y-3">
                        {memories.map((item) => (
                          <li
                            key={item.id}
                            data-testid="memory-item"
                            className="border-2 border-brutal-text/60 bg-brutal-accent px-3.5 py-3 flex flex-col gap-2 shadow-[3px_3px_0_0_#1a0101]"
                          >
                            <p className="font-mono text-xs md:text-sm text-brutal-text leading-relaxed">
                              {item.content}
                            </p>
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-xs text-outline tabular-nums">
                                {formatDate(item.valid_from)} · {Math.round(item.confidence * 100)}%
                              </span>
                              <button
                                type="button"
                                data-testid="forget-memory-button"
                                aria-label={`Forget memory: ${item.content}`}
                                onClick={() => setPendingForget(item)}
                                className="inline-flex items-center gap-1.5 min-h-11 px-3 border-2 border-error/70 bg-brutal-bg font-mono text-xs font-bold uppercase text-error hover:bg-error hover:text-brutal-accent transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text"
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
