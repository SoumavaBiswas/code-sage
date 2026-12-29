"use client";

import React, { useState } from "react";
import { Check, Copy, FileCode2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function CodeBlock({
  code,
  language = "text",
  filePath,
  startLine = 1,
  endLine,
  symbolName,
  className,
}: {
  code: string;
  language?: string;
  filePath?: string;
  startLine?: number;
  endLine?: number;
  symbolName?: string | null;
  className?: string;
}) {
  const [copied, setCopied] = useState(false);
  const cleanedLines = code.replace(/^# File:.*\n/, "").split("\n");

  const handleCopy = () => {
    navigator.clipboard.writeText(cleanedLines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className={cn("overflow-hidden rounded-lg border border-border bg-zinc-950 text-zinc-100", className)}>
      <div className="flex items-center justify-between border-b border-zinc-800 bg-zinc-900/90 px-3 py-1.5 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <FileCode2 className="h-3.5 w-3.5 text-indigo-400 shrink-0" />
          <span className="truncate font-mono text-zinc-200">{filePath || language}</span>
          {startLine && endLine && (
            <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-400">
              L{startLine}-{endLine}
            </span>
          )}
          {symbolName && (
            <span className="rounded bg-indigo-500/20 px-1.5 py-0.5 font-mono text-[10px] text-indigo-300">
              {symbolName}
            </span>
          )}
        </div>
        <button
          onClick={handleCopy}
          className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] text-zinc-400 hover:bg-zinc-800 hover:text-zinc-100"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <div className="overflow-x-auto p-3 font-mono text-xs leading-relaxed">
        {cleanedLines.map((line, idx) => (
          <div key={idx} className="flex">
            <span className="mr-4 w-9 shrink-0 select-none text-right text-zinc-600">
              {startLine + idx}
            </span>
            <span className="whitespace-pre text-zinc-100">{line || " "}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
