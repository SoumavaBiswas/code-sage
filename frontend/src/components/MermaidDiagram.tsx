"use client";

import React, { useEffect, useId, useState } from "react";
import { useTheme } from "@/components/ThemeProvider";

/**
 * Normalize Mermaid v10->v11 syntax quirks (invalid `field` ER attribute keys,
 * reserved sequenceDiagram keywords like `create`/`destroy`/`end`/`loop`/`note` used as participant IDs)
 * so cached, stored, or LLM-generated diagrams render cleanly without syntax errors.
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

  if (trimmed.startsWith("sequenceDiagram")) {
    // Remap all participant/actor IDs to keyword-proof P0, P1, ... aliases
    const aliasMap = new Map<string, string>();
    const getSafeId = (id: string) => {
      const k = id.trim();
      if (!aliasMap.has(k)) {
        aliasMap.set(k, `P${aliasMap.size}`);
      }
      return aliasMap.get(k)!;
    };

    const lines = trimmed.split("\n");
    const rewritten: string[] = [];
    for (const line of lines) {
      // participant <id> as <label>  OR  participant <id>
      const pMatch = line.match(/^(\s*)(participant|actor)\s+([^\s:]+)(?:\s+as\s+(.+))?\s*$/);
      if (pMatch) {
        const [, indent, kind, rawId, rawLabel] = pMatch;
        const safeId = getSafeId(rawId);
        const label = (rawLabel || rawId).trim().replace(/[;#]/g, " ");
        rewritten.push(`${indent}${kind} ${safeId} as ${label}`);
        continue;
      }
      // Edge line: <src><arrow><dst>: <msg>
      const eMatch = line.match(/^(\s*)([^\s\-><:]+)\s*(--?>>?[-+]?|--?x|--?\)|->|-->)\s*([^\s:]+)\s*:\s*(.*)$/);
      if (eMatch) {
        const [, indent, src, arrow, dst, msg] = eMatch;
        const sId = aliasMap.get(src.trim()) || getSafeId(src);
        const dId = aliasMap.get(dst.trim()) || getSafeId(dst);
        const cleanMsg = msg.replace(/[;#]/g, " ");
        rewritten.push(`${indent}${sId}${arrow}${dId}: ${cleanMsg}`);
        continue;
      }
      rewritten.push(line);
    }
    return rewritten.join("\n");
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
