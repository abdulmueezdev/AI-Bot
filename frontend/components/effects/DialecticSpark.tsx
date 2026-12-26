interface DialecticSparkProps {
  isActive?: boolean;
}

export default function DialecticSpark({ isActive = true }: DialecticSparkProps) {
  if (!isActive) return null;

  return (
    <span className="inline-flex items-center px-2 py-0.5 mb-2 rounded-sm border border-red-800/30 bg-red-50 font-mono text-xs text-red-900">
      Dialectic
    </span>
  );
}
