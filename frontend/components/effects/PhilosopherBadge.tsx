/* eslint-disable @next/next/no-img-element */

interface PhilosopherBadgeProps {
  name: string;
  imageUrl?: string;
}

export default function PhilosopherBadge({
  name,
  imageUrl,
}: PhilosopherBadgeProps) {
  return (
    <span className="inline-flex items-center gap-1.5 px-2 py-0.5 mx-0.5 align-baseline rounded-sm bg-stone-200/80 border border-stone-300 font-mono text-xs text-stone-900">
      {imageUrl ? (
        <img
          src={imageUrl}
          alt={name}
          className="size-3.5 rounded-full object-cover"
        />
      ) : (
        <span
          aria-hidden="true"
          className="size-3.5 rounded-sm bg-stone-800 text-stone-50 inline-flex items-center justify-center text-[10px] leading-none uppercase"
        >
          {name.charAt(0)}
        </span>
      )}
      <span>{name}</span>
    </span>
  );
}
