"use client";

import React from "react";
import { Blocks, CheckCircle2, Code2, Sparkles } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function DesignPatternsView({
  systemModel,
  onOpenFile,
  onAskTutor,
}: {
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const patterns: any[] = systemModel?.design_patterns || [];

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div>
        <h2 className="text-base font-semibold flex items-center gap-2">
          <Blocks className="h-4 w-4 text-primary" />
          Evidence-Backed Design Patterns & Architectural Decisions ({patterns.length})
        </h2>
        <p className="text-xs text-muted-foreground">
          Only patterns directly supported by AST and structural implementation evidence are listed below.
        </p>
      </div>

      {patterns.length === 0 ? (
        <Card className="p-8 text-center text-xs text-muted-foreground">
          No formal architectural design patterns were strongly detected in this repository.
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {patterns.map((p) => (
            <Card key={p.pattern} className="p-5 space-y-3.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-base font-bold">{p.pattern}</h3>
                    <Badge variant="success" className="text-[10px]">
                      {p.confidence}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-foreground/90 leading-relaxed">{p.plain_explanation}</p>
                </div>
              </div>

              <div className="rounded-lg bg-secondary/40 p-3 text-xs space-y-1.5">
                <p>
                  <strong className="text-foreground">Why it helps this system:</strong>{" "}
                  <span className="text-muted-foreground">{p.why_useful_here}</span>
                </p>
                <p>
                  <strong className="text-foreground">How components interact:</strong>{" "}
                  <span className="text-muted-foreground">{p.interaction}</span>
                </p>
                <p>
                  <strong className="text-foreground">Consistency check:</strong>{" "}
                  <span className="text-muted-foreground">{p.consistency_note}</span>
                </p>
              </div>

              <div className="grid gap-2 sm:grid-cols-2 text-xs">
                <div>
                  <p className="font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Benefits
                  </p>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5 text-muted-foreground">
                    {(p.benefits || []).map((b: string, i: number) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold text-foreground">Trade-offs & Alternatives</p>
                  <p className="mt-1 text-muted-foreground">{(p.trade_offs || []).join(" ")}</p>
                  <p className="mt-1 text-muted-foreground">
                    <strong>Alt:</strong> {(p.alternatives || []).join(" · ")}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3">
                <div className="flex flex-wrap gap-1.5">
                  {(p.implementation_files || []).slice(0, 3).map((fp: string) => (
                    <button
                      key={fp}
                      type="button"
                      onClick={() => onOpenFile(fp)}
                      className="inline-flex items-center gap-1 rounded border border-border bg-background px-2 py-0.5 font-mono text-[10px] text-primary hover:border-primary"
                    >
                      <Code2 className="h-2.5 w-2.5" /> {fp}
                    </button>
                  ))}
                </div>
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() =>
                    onAskTutor(
                      `Walk me through how the "${p.pattern}" is implemented in ${p.implementation_files?.[0] || "this codebase"} and what trade-offs it introduces.`,
                      "why_chosen"
                    )
                  }
                >
                  <Sparkles className="h-3 w-3" /> Discuss with Tutor
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
