"use client";

import React, { useState } from "react";
import { GitBranch, Sparkles, Database, Zap, Code2 } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { MermaidDiagram } from "@/components/MermaidDiagram";

export function WorkflowsView({
  systemModel,
  onOpenFile,
  onAskTutor,
}: {
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const workflows: any[] = systemModel?.workflows || [];
  const [selectedId, setSelectedId] = useState<string>(workflows[0]?.id || "");
  const active = workflows.find((w) => w.id === selectedId) || workflows[0] || null;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Discovered Workflows */}
        <div className="lg:col-span-4 space-y-2.5">
          <h2 className="text-sm font-semibold px-1">Discovered End-to-End Workflows ({workflows.length})</h2>
          {workflows.length === 0 ? (
            <Card className="p-4 text-xs text-muted-foreground">
              No HTTP/API workflows discovered in this repository.
            </Card>
          ) : (
            workflows.map((wf) => (
              <button
                key={wf.id}
                type="button"
                onClick={() => setSelectedId(wf.id)}
                className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                  active?.id === wf.id
                    ? "border-primary bg-primary/8 ring-1 ring-primary"
                    : "border-border bg-card hover:bg-secondary/40"
                }`}
              >
                <p className="font-mono text-xs font-semibold text-primary truncate">{wf.name}</p>
                <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{wf.business_scenario}</p>
                <div className="mt-2 flex flex-wrap gap-1.5 text-[10px] text-muted-foreground">
                  <Badge variant="outline" className="text-[10px]">
                    {wf.stages?.length || 0} stages
                  </Badge>
                  {wf.persistence_ops?.length > 0 && (
                    <Badge variant="secondary" className="text-[10px]">
                      {wf.persistence_ops.length} DB ops
                    </Badge>
                  )}
                  {wf.async_boundaries?.length > 0 && (
                    <Badge variant="warning" className="text-[10px]">
                      Async
                    </Badge>
                  )}
                </div>
              </button>
            ))
          )}
        </div>

        {/* Right: Active Workflow Trace + Sequence Diagram */}
        <div className="lg:col-span-8 space-y-4">
          {active && (
            <Card className="p-6 space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-lg font-bold font-mono">{active.name}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">{active.business_scenario}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Initiated by: <code className="text-primary">{active.initiating_component}</code>
                  </p>
                </div>
                <Button
                  size="sm"
                  onClick={() =>
                    onAskTutor(
                      `Walk me through the complete end-to-end execution of "${active.name}", including failure handling and database persistence.`,
                      "trace_flow"
                    )
                  }
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Walk Through with KT Tutor
                </Button>
              </div>

              {active.sequence_mermaid && (
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-muted-foreground">Verified Sequence Diagram</p>
                  <MermaidDiagram chart={active.sequence_mermaid} />
                </div>
              )}

              <div className="space-y-2">
                <p className="text-xs font-semibold text-muted-foreground">Execution Stages</p>
                <ol className="space-y-2">
                  {(active.stages || []).map((st: any) => (
                    <li
                      key={st.stage}
                      className="flex items-start justify-between gap-3 rounded-lg border border-border bg-background/70 p-3 text-xs"
                    >
                      <div className="flex items-start gap-2.5 min-w-0">
                        <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/15 font-mono text-[11px] font-bold text-primary">
                          {st.stage}
                        </span>
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-semibold">{st.component}</span>
                            <Badge variant="outline" className="text-[10px]">
                              {String(st.boundary).replace("_", " ")}
                            </Badge>
                          </div>
                          <p className="mt-0.5 text-muted-foreground">{st.action}</p>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => onOpenFile(st.file_path)}
                        className="inline-flex items-center gap-1 font-mono text-[11px] text-primary hover:underline shrink-0"
                      >
                        <Code2 className="h-3 w-3" />
                        {st.file_path}:L{st.line}
                      </button>
                    </li>
                  ))}
                </ol>
              </div>

              {(active.persistence_ops?.length > 0 || active.async_boundaries?.length > 0) && (
                <div className="grid gap-3 sm:grid-cols-2 border-t border-border pt-4 text-xs">
                  <div className="space-y-1">
                    <p className="font-semibold flex items-center gap-1.5">
                      <Database className="h-3.5 w-3.5 text-primary" /> Verified Persistence Operations
                    </p>
                    <p className="text-muted-foreground">
                      {active.persistence_ops?.length ? active.persistence_ops.join(" · ") : "Read-only / indirect persistence"}
                    </p>
                  </div>
                  <div className="space-y-1">
                    <p className="font-semibold flex items-center gap-1.5">
                      <Zap className="h-3.5 w-3.5 text-amber-500" /> Async / Event Boundaries
                    </p>
                    <p className="text-muted-foreground">
                      {active.async_boundaries?.length ? active.async_boundaries.join(", ") : "Synchronous execution path"}
                    </p>
                  </div>
                </div>
              )}
            </Card>
          )}
        </div>
      </div>

      {/* Domain ER & State Lifecycle Visual Reference */}
      {(systemModel?.er_mermaid || systemModel?.state_mermaid) && (
        <div className="grid gap-5 lg:grid-cols-2">
          {systemModel.er_mermaid && (
            <Card className="p-5 space-y-2.5">
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <Database className="h-4 w-4 text-primary" />
                Domain Entity Relationship Diagram
              </h3>
              <MermaidDiagram chart={systemModel.er_mermaid} />
            </Card>
          )}
          {systemModel.state_mermaid && (
            <Card className="p-5 space-y-2.5">
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <GitBranch className="h-4 w-4 text-primary" />
                Verified Lifecycle State Machine
              </h3>
              <MermaidDiagram chart={systemModel.state_mermaid} />
              {systemModel.state_caption && (
                <p className="text-xs text-muted-foreground">{systemModel.state_caption}</p>
              )}
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
