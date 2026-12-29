"use client";

import React, { useEffect, useId, useState } from "react";
import { useTheme } from "@/components/ThemeProvider";

/**
 * Normalize minor Mermaid v10->v11 syntax quirks (e.g. invalid `field` ER attribute key)
 * so cached or LLM-generated diagrams render cleanly without triggering Mermaid syntax errors.
 */
function sanitizeMermaidChart(raw: string): string {
  const trimmed = (raw || "").trim();
  if (!trimmed) return "";

  if (trimmed.startsWith("erDiagram")) {
    return trimmed
      .split("\n")
      .map((line) => {
        // Mermaid v11 only permits PK, FK, UK (or nothing) as the 3rd attribute token
        const m = line.match(/^(\s+)([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*$/);
        if (m) {
          const [, indent, dtype, col, keyTok] = m;
          const upper = keyTok.toUpperCase();
          if (upper === "PK" || upper === "FK" || upper === "UK") {
            return `${indent}${dtype} ${col} ${upper}`;
          }
          return `${indent}${dtype} ${col}`;
        }
        return line;
      })
      .join("\n");
  }

  return trimmed;
}

export function MermaidDiagram({ chart }: { chart: string }) {
  const id = useId().replace(/[^A-Za-z0-9_]/g, "");
  const { theme } = useTheme();
  const [svg, setSvg] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function render() {
      const cleaned = sanitizeMermaidChart(chart);
      if (!cleaned) return;
      const renderId = `mmd_${id}_${Date.now()}`;
      try {
        const mermaid = (await import("mermaid")).default;
        mermaid.initialize({
          startOnLoad: false,
          suppressErrorRendering: true,
          theme: theme === "dark" ? "dark" : "default",
          securityLevel: "strict",
          flowchart: { curve: "basis", htmlLabels: false },
        });
        // Validate syntax first so Mermaid never injects a bomb SVG into document.body
        await mermaid.parse(cleaned);
        const { svg: rendered } = await mermaid.render(renderId, cleaned);
        if (!cancelled) {
          setSvg(rendered);
          setError(null);
        }
      } catch (err: any) {
        if (!cancelled) {
          setError(err?.message || "Unable to render diagram");
          setSvg("");
        }
      } finally {
        // Always remove any temporary container Mermaid may have appended to document.body
        if (typeof document !== "undefined") {
          document.getElementById(`d${renderId}`)?.remove();
          document.getElementById(renderId)?.remove();
        }
      }
    }
    render();
    return () => {
      cancelled = true;
    };
  }, [chart, theme, id]);

  if (error || !svg) {
    return (
      <pre className="overflow-x-auto rounded-lg border border-border bg-secondary/50 p-4 font-mono text-xs text-muted-foreground">
        {chart}
      </pre>
    );
  }

  return (
    <div
      className="overflow-x-auto rounded-lg border border-border bg-background/60 p-4 flex justify-center [&>svg]:max-w-full [&>svg]:h-auto"
      dangerouslySetInnerHTML={{ __html: svg }}
    />
  );
}
