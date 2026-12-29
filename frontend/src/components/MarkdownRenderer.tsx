"use client";

import React from "react";
import { CodeBlock } from "@/components/CodeBlock";
import { MermaidDiagram } from "@/components/MermaidDiagram";

function renderInline(text: string): React.ReactNode[] {
  // Handle **bold**, `code`, and _italic_ safely without raw HTML injection
  const parts = text.split(/(\*\*[^*]+\*\*|`[^`]+`|\_[^_]+\_)/g);
  return parts.map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={i} className="font-semibold text-foreground">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code
          key={i}
          className="rounded bg-secondary px-1.5 py-0.5 font-mono text-[0.82em] text-primary"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("_") && part.endsWith("_") && part.length > 2) {
      return (
        <em key={i} className="italic text-muted-foreground">
          {part.slice(1, -1)}
        </em>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

export function MarkdownRenderer({ content }: { content: string }) {
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="space-y-3 text-sm leading-relaxed text-foreground/90">
      {segments.map((seg, idx) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const inner = seg.slice(3, -3);
          const firstNl = inner.indexOf("\n");
          const lang = firstNl > 0 ? inner.slice(0, firstNl).trim().toLowerCase() : "text";
          const code = firstNl > 0 ? inner.slice(firstNl + 1) : inner;
          if (lang === "mermaid") {
            return <MermaidDiagram key={idx} chart={code} />;
          }
          return <CodeBlock key={idx} code={code} language={lang || "text"} />;
        }

        const blocks = seg.split(/\n\n+/).filter((b) => b.trim());
        return (
          <React.Fragment key={idx}>
            {blocks.map((block, bIdx) => {
              const trimmed = block.trim();
              if (trimmed.startsWith("### ")) {
                return (
                  <h4 key={bIdx} className="pt-1 text-base font-semibold tracking-tight text-foreground">
                    {renderInline(trimmed.slice(4))}
                  </h4>
                );
              }
              if (trimmed.startsWith("## ")) {
                return (
                  <h3 key={bIdx} className="pt-2 text-lg font-semibold tracking-tight text-foreground">
                    {renderInline(trimmed.slice(3))}
                  </h3>
                );
              }
              if (trimmed.startsWith("> ")) {
                return (
                  <blockquote
                    key={bIdx}
                    className="rounded-r-lg border-l-2 border-primary bg-accent/40 px-3.5 py-2 text-xs text-foreground/90"
                  >
                    {renderInline(trimmed.replace(/^>\s*/gm, ""))}
                  </blockquote>
                );
              }
              const lines = trimmed.split("\n");
              if (lines.every((l) => /^[-*]\s+/.test(l.trim()) || /^\d+\.\s+/.test(l.trim()))) {
                const isOrdered = /^\d+\.\s+/.test(lines[0].trim());
                const ListTag = isOrdered ? "ol" : "ul";
                return (
                  <ListTag
                    key={bIdx}
                    className={
                      isOrdered
                        ? "list-decimal space-y-1.5 pl-5"
                        : "list-disc space-y-1.5 pl-5"
                    }
                  >
                    {lines.map((l, lIdx) => (
                      <li key={lIdx}>{renderInline(l.trim().replace(/^([-*]|\d+\.)\s+/, ""))}</li>
                    ))}
                  </ListTag>
                );
              }
              return <p key={bIdx}>{renderInline(trimmed)}</p>;
            })}
          </React.Fragment>
        );
      })}
    </div>
  );
}
