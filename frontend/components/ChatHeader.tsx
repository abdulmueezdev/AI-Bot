"use client";

interface ChatHeaderProps {
  onOpenArchive: () => void;
  onClear: () => void;
  archiveBadgeCount: number;
  hasMessages: boolean;
}

export default function ChatHeader({
  onOpenArchive,
  onClear,
  archiveBadgeCount,
  hasMessages,
}: ChatHeaderProps) {
  return (
    <header
      className="flex justify-between items-start w-full max-w-full overflow-hidden px-4 md:px-8 py-4 md:py-6 bg-transparent z-10 shrink-0 box-border"
      style={{ paddingTop: "max(1rem, env(safe-area-inset-top))" }}
    >
      <div className="flex items-center shrink-0">
        <div
          aria-hidden="true"
          className="w-12 h-12 md:w-16 md:h-16 bg-brutal-accent flex items-center justify-center border-4 border-brutal-text shadow-[4px_4px_0_0_#fff5e6] transform -rotate-6"
        >
          <span className="font-headline-lg font-black text-2xl md:text-3xl text-brutal-text">
            K.
          </span>
        </div>
      </div>

      <div className="text-left flex-1 ml-4 md:ml-8 mt-1 md:mt-2 min-w-0">
        <h1 className="font-headline-lg font-black text-2xl md:text-4xl lg:text-5xl text-brutal-text uppercase tracking-tighter m-0 leading-none truncate">
          Franz Kafka
        </h1>
        <p className="hidden sm:block font-mono text-xs md:text-sm text-outline mt-1 md:mt-2 font-bold tracking-widest">
          PRAGUE · 1924
        </p>
      </div>

      <nav
        aria-label="Correspondence actions"
        className="flex flex-col items-end space-y-2 md:space-y-3 mt-1 shrink-0 ml-2"
      >
        <button
          type="button"
          data-testid="open-archive-drawer"
          onClick={onOpenArchive}
          className="min-h-11 flex items-center space-x-2 border-2 border-brutal-text px-3 py-1.5 bg-brutal-accent text-brutal-text shadow-[2px_2px_0_0_#fff5e6] hover:bg-brutal-text hover:text-brutal-bg transition-colors duration-200 font-mono text-xs md:text-sm font-bold tracking-widest uppercase whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text focus-visible:ring-offset-2 focus-visible:ring-offset-brutal-bg"
        >
          <span>Archive</span>
          {archiveBadgeCount > 0 ? (
            <span className="px-1.5 py-0.5 bg-error text-brutal-accent text-[11px] leading-none font-black tabular-nums">
              {archiveBadgeCount}
            </span>
          ) : null}
        </button>

        {hasMessages ? (
          <button
            type="button"
            data-testid="clear-conversation"
            onClick={onClear}
            className="min-h-11 flex items-center text-brutal-text hover:text-error transition-colors duration-200 border-b-2 border-brutal-text px-1 font-mono text-[11px] md:text-sm uppercase tracking-widest whitespace-nowrap focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brutal-text"
          >
            Clear Record
          </button>
        ) : null}
      </nav>
    </header>
  );
}
