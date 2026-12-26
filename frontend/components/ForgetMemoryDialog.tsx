"use client";

import * as AlertDialog from "@radix-ui/react-alert-dialog";
import type { MemoryItem } from "@/lib/api";

interface ForgetMemoryDialogProps {
  memory: MemoryItem | null;
  deleting: boolean;
  onCancel: () => void;
  onConfirm: (memory: MemoryItem) => void;
}

export default function ForgetMemoryDialog({
  memory,
  deleting,
  onCancel,
  onConfirm,
}: ForgetMemoryDialogProps) {
  return (
    <AlertDialog.Root
      open={Boolean(memory)}
      onOpenChange={(open) => {
        if (!open && !deleting) onCancel();
      }}
    >
      <AlertDialog.Portal>
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-stone-900/40 transition-opacity duration-150 ease-out motion-reduce:transition-none" />
        <AlertDialog.Content
          data-testid="forget-memory-dialog"
          className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-sm border border-stone-300 bg-stone-50 p-6 shadow-lg focus:outline-none"
        >
          <AlertDialog.Title className="font-display text-xl font-semibold text-stone-900 text-balance">
            Forget this remembered fact?
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 text-sm text-stone-700 leading-relaxed text-pretty">
            This permanently removes the record below from your private recall.
            This action cannot be undone.
          </AlertDialog.Description>

          {memory ? (
            <p className="mt-4 rounded-sm border border-stone-200 bg-white px-3 py-2.5 text-sm text-stone-900 text-pretty">
              {memory.content}
            </p>
          ) : null}

          <div className="mt-6 flex items-center justify-end gap-2">
            <AlertDialog.Cancel asChild>
              <button
                type="button"
                disabled={deleting}
                className="min-h-11 px-4 rounded-sm border border-stone-300 bg-white font-mono text-xs text-stone-800 hover:bg-stone-100 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50 disabled:opacity-50"
              >
                Cancel
              </button>
            </AlertDialog.Cancel>
            <button
              type="button"
              data-testid="confirm-forget-memory"
              disabled={deleting || !memory}
              onClick={() => memory && onConfirm(memory)}
              className="min-h-11 px-4 rounded-sm bg-red-800 font-mono text-xs text-stone-50 hover:bg-red-900 transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50 disabled:opacity-50"
            >
              {deleting ? "Forgetting..." : "Forget permanently"}
            </button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
