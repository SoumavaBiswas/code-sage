"use client";

import React, { useState } from "react";
import { ShieldAlert, Sparkles, Code2, CheckCircle2 } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function ArchitectureReviewView({
  systemModel,
  onOpenFile,
  onAskTutor,
}: {
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const reviews: any[] = systemModel?.architecture_review || [];
  const [filter, setFilter] = useState<"all" | "Observed Problem" | "Potential Future Risk">("all");

  const filtered = reviews.filter((r) => filter === "all" || r.classification === filter);

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-500" />
            Principal Architect Review & Prioritized Recommendations ({reviews.length})
          </h2>
          <p className="text-xs text-muted-foreground">
            Evidence-backed review separating concrete observed gaps from potential future risks—prioritized by impact, risk, and complexity.
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-secondary p-0.5 text-xs font-medium">
          {(["all", "Observed Problem", "Potential Future Risk"] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              className={`rounded-md px-3 py-1 transition-colors ${
                filter === f ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"
              }`}
            >
              {f === "all" ? "All Findings" : f}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <Card className="p-8 text-center space-y-2">
          <CheckCircle2 className="mx-auto h-6 w-6 text-emerald-500" />
          <p className="text-sm font-medium">No architecture issues flagged under this filter.</p>
        </Card>
      ) : (
        <div className="space-y-4">
          {filtered.map((rec) => (
            <Card key={rec.id} className="p-5 space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge
                      variant={
                        rec.priority === "High"
                          ? "danger"
                          : rec.priority === "Medium"
                          ? "warning"
                          : "secondary"
                      }
                    >
                      {rec.priority} Priority
                    </Badge>
                    <Badge variant={rec.classification === "Observed Problem" ? "warning" : "outline"}>
                      {rec.classification}
                    </Badge>
                    <Badge variant="secondary">{rec.category}</Badge>
                    <span className="text-[11px] text-muted-foreground">
                      Risk: <strong>{rec.risk}</strong> · Effort: <strong>{rec.complexity}</strong>
                    </span>
                  </div>
                  <h3 className="text-base font-bold">{rec.title}</h3>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    onAskTutor(
                      `Help me design a safe implementation plan for this architecture review finding: "${rec.title}" (${rec.existing_implementation}).`,
                      "what_to_improve"
                    )
                  }
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Plan Fix with Tutor
                </Button>
              </div>

              <div className="grid gap-3 md:grid-cols-2 text-xs">
                <div className="rounded-lg bg-secondary/40 p-3.5 space-y-1.5">
                  <p>
                    <strong className="text-foreground">1. Existing Implementation:</strong>{" "}
                    <span className="text-muted-foreground">{rec.existing_implementation}</span>
                  </p>
                  <p>
                    <strong className="text-foreground">2. Identified Limitation:</strong>{" "}
                    <span className="text-muted-foreground">{rec.limitation}</span>
                  </p>
                  <p>
                    <strong className="text-foreground">3. Why It Matters:</strong>{" "}
                    <span className="text-muted-foreground">{rec.why_it_matters}</span>
                  </p>
                </div>

                <div className="rounded-lg border border-primary/20 bg-primary/5 p-3.5 space-y-1.5">
                  <p>
                    <strong className="text-foreground">4. Proposed Improvement:</strong>{" "}
                    <span className="text-foreground/90">{rec.proposed_improvement}</span>
                  </p>
                  <p>
                    <strong className="text-foreground">5. Trade-offs Introduced:</strong>{" "}
                    <span className="text-muted-foreground">{rec.trade_offs}</span>
                  </p>
                  <p>
                    <strong className="text-foreground">6. Expected Impact:</strong>{" "}
                    <span className="text-muted-foreground">{rec.expected_impact}</span>
                  </p>
                </div>
              </div>

              {rec.affected_components?.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 text-xs pt-1">
                  <span className="text-muted-foreground font-medium">Affected components/files:</span>
                  {rec.affected_components.map((fp: string) =>
                    fp.includes(".") ? (
                      <button
                        key={fp}
                        type="button"
                        onClick={() => onOpenFile(fp)}
                        className="inline-flex items-center gap-1 rounded border border-border bg-background px-2 py-0.5 font-mono text-[11px] text-primary hover:border-primary"
                      >
                        <Code2 className="h-3 w-3" /> {fp}
                      </button>
                    ) : (
                      <Badge key={fp} variant="outline" className="font-mono text-[11px]">
                        {fp}
                      </Badge>
                    )
                  )}
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
