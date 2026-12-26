import React, { useMemo, useRef } from "react";
import PhilosopherBadge from "@/components/effects/PhilosopherBadge";
import QuoteCard from "@/components/effects/QuoteCard";

const PHILOSOPHERS = [
  "Nietzsche",
  "Camus",
  "Socrates",
  "Plato",
  "Aristotle",
  "Marcus Aurelius",
];
const PHILOSOPHERS_REGEX = new RegExp(`(${PHILOSOPHERS.join("|")})`, "gi");

export function useStreamParser(text: string) {
  const stateRef = useRef({
    lastText: "",
    processedLength: 0,
    elements: [] as React.ReactNode[],
    foundPhilosophers: new Set<string>(),
    buffer: "",
  });

  return useMemo(() => {
    const state = stateRef.current;

    if (
      text.length < state.processedLength ||
      !text.startsWith(state.lastText.slice(0, state.processedLength))
    ) {
      state.processedLength = 0;
      state.elements = [];
      state.foundPhilosophers.clear();
      state.buffer = "";
    }

    const newText = text.slice(state.processedLength);
    state.lastText = text;
    if (!newText && state.elements.length > 0 && !state.buffer) {
      return {
        elements: state.elements,
        hasDialecticSpark: state.foundPhilosophers.size > 1,
      };
    }

    state.buffer += newText;
    state.processedLength = text.length;

    PHILOSOPHERS.forEach((p) => {
      if (new RegExp(p, "i").test(newText)) {
        state.foundPhilosophers.add(p);
      }
    });

    let i = 0;
    while (i < state.buffer.length) {
      const quoteIdx = state.buffer.indexOf('"', i);
      if (quoteIdx === -1) {
        const lastSpaceIdx = state.buffer.lastIndexOf(" ");
        if (lastSpaceIdx > i) {
          const textChunk = state.buffer.substring(i, lastSpaceIdx + 1);
          processTextChunk(textChunk, state.elements, state.processedLength, i);
          i = lastSpaceIdx + 1;
        }
        break;
      }

      if (quoteIdx > i) {
        const textChunk = state.buffer.substring(i, quoteIdx);
        processTextChunk(textChunk, state.elements, state.processedLength, i);
      }

      const endQuoteIdx = state.buffer.indexOf('"', quoteIdx + 1);
      if (endQuoteIdx === -1) {
        i = quoteIdx;
        break;
      }

      const quoteText = state.buffer.substring(quoteIdx + 1, endQuoteIdx);
      state.elements.push(
        <QuoteCard
          key={`quote-${state.processedLength}-${i}`}
          text={quoteText}
          author="Quoted Passage"
        />
      );
      i = endQuoteIdx + 1;
    }

    state.buffer = state.buffer.substring(i);

    const displayElements = [...state.elements];
    if (state.buffer) {
      const tempElements: React.ReactNode[] = [];
      processTextChunk(state.buffer, tempElements, state.processedLength, "pending");
      displayElements.push(...tempElements);
    }

    return {
      elements: displayElements,
      hasDialecticSpark: state.foundPhilosophers.size > 1,
    };
  }, [text]);
}

function processTextChunk(
  text: string,
  elements: React.ReactNode[],
  lengthInfo: number,
  offset: number | string
) {
  if (!text) return;
  const parts = text.split(PHILOSOPHERS_REGEX);
  parts.forEach((seg, i) => {
    if (!seg) return;
    const matchedPhil = PHILOSOPHERS.find(
      (p) => p.toLowerCase() === seg.toLowerCase()
    );
    if (matchedPhil) {
      elements.push(
        <PhilosopherBadge
          key={`badge-${lengthInfo}-${offset}-${i}`}
          name={matchedPhil}
        />
      );
    } else {
      elements.push(
        <span key={`text-${lengthInfo}-${offset}-${i}`}>{seg}</span>
      );
    }
  });
}
