interface QuoteCardProps {
  text: string;
  author: string;
  source?: string;
}

export default function QuoteCard({ text, author, source }: QuoteCardProps) {
  return (
    <blockquote className="my-4 pl-4 pr-3 py-3 border-l-2 border-red-800 bg-stone-100 text-stone-800 italic text-base leading-relaxed text-pretty transition-opacity duration-200 ease-out motion-reduce:transition-none">
      <p>&ldquo;{text}&rdquo;</p>
      <footer className="mt-2 font-mono text-xs not-italic text-stone-600">
        <span>{author}</span>
        {source ? <span>, {source}</span> : null}
      </footer>
    </blockquote>
  );
}
