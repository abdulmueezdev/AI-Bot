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
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-brutal-accent/80 transition-opacity duration-150 ease-out motion-reduce:transition-none" />
        <AlertDialog.Content
          data-testid="forget-memory-dialog"
          className="fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 border-4 border-brutal-text bg-brutal-bg p-6 shadow-[8px_8px_0_0_#1a0101] focus:outline-none"
        >
          <AlertDialog.Title className="font-headline-lg text-2xl font-black text-brutal-text uppercase tracking-tight">
            Forget this remembered fact?
          </AlertDialog.Title>
          <AlertDialog.Description className="mt-2 font-mono text-xs md:text-sm text-outline leading-relaxed">
            This permanently removes the record below from your private recall.
            This action cannot be undone.
          </AlertDialog.Description>

          {memory ? (
            <p className="mt-4 border-2 border-brutal-text/60 bg-brutal-accent px-3 py-2.5 font-mono text-sm text-brutal-text">
              {memory.content}
            </p>
          ) : null}

          <div className="mt-6 flex items-center justify-end gap-3">
            <AlertDialog.Cancel asChild>
              <button
                type="button"
                disabled={deleting}
                className="min-h-11 px-4 border-2 border-brutal-text bg-brutal-accent font-mono text-xs font-bold uppercase tracking-widest text-brutal-text hover:bg-brutal-text hover:text-brutal-bg transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text disabled:opacity-50"
              >
                Cancel
              </button>
            </AlertDialog.Cancel>
            <button
              type="button"
              data-testid="confirm-forget-memory"
              disabled={deleting || !memory}
              onClick={() => memory && onConfirm(memory)}
              className="min-h-11 px-4 border-2 border-error bg-error font-mono text-xs font-black uppercase tracking-widest text-brutal-accent hover:bg-brutal-text hover:border-brutal-text transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text disabled:opacity-50"
            >
              {deleting ? "Forgetting..." : "Forget permanently"}
            </button>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
