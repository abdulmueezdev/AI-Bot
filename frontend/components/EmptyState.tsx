"use client";

interface EmptyStateProps {
  onSelectPrompt: (prompt: string) => void;
  disabled: boolean;
}

const STARTER_PROMPTS = [
  "Why does waiting before a closed door feel heavier than the verdict itself?",
  "What do you make of Marcus Aurelius telling us to endure what we cannot alter?",
  "Is there hope in the letters we hesitate to mail?",
];

export default function EmptyState({ onSelectPrompt, disabled }: EmptyStateProps) {
  return (
    <section className="flex flex-col items-start justify-center min-h-[50dvh] py-10">
      <p className="font-mono text-xs text-stone-600 mb-3">
        Archival correspondence, pre-June 1924
      </p>
      <h2 className="font-display text-2xl md:text-3xl font-semibold text-stone-900 text-balance leading-snug max-w-xl">
        Write a letter to Franz Kafka.
      </h2>
      <p className="mt-3 text-base text-stone-700 text-pretty max-w-xl leading-relaxed">
        Replies draw from letters, diaries, and classical texts up to 1924.
        Every cited source and remembered fact remains inspectable in the Archive.
      </p>

      <div className="mt-6 flex flex-col gap-2 w-full max-w-xl">
        {STARTER_PROMPTS.map((prompt) => (
          <button
            key={prompt}
            type="button"
            disabled={disabled}
            onClick={() => onSelectPrompt(prompt)}
            className="text-left min-h-11 px-4 py-3 rounded-sm border border-stone-200 bg-white hover:border-stone-400 hover:bg-stone-100 text-sm text-stone-800 text-pretty transition-colors duration-150 ease-out motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-800 focus-visible:ring-offset-2 focus-visible:ring-offset-stone-50 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {prompt}
          </button>
        ))}
      </div>
    </section>
  );
}
