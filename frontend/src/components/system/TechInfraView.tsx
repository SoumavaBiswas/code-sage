"use client";

import React from "react";
import { Cpu, Server, Sparkles, CheckCircle2, AlertTriangle, Code2 } from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function TechInfraView({
  systemModel,
  onOpenFile,
  onAskTutor,
}: {
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const techList: any[] = systemModel?.technology_intelligence || [];
  const infra = systemModel?.infrastructure_summary || {};

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Infrastructure & Deployment Summary */}
      <Card className="p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <Server className="h-4 w-4 text-primary" />
            Deployment, Runtime & Operational Infrastructure
          </h2>
          <Badge variant="outline">{infra.test_count || 0} indexed tests</Badge>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 text-xs">
          <div className="rounded-lg bg-secondary/50 p-3 space-y-1">
            <p className="font-semibold">Compose Services</p>
            <p className="text-muted-foreground">
              {infra.compose_services?.length ? infra.compose_services.join(", ") : "None detected"}
            </p>
          </div>
          <div className="rounded-lg bg-secondary/50 p-3 space-y-1">
            <p className="font-semibold">Dockerfiles</p>
            <p className="text-muted-foreground font-mono truncate">
              {infra.dockerfiles?.length ? infra.dockerfiles.join(", ") : "None detected"}
            </p>
          </div>
          <div className="rounded-lg bg-secondary/50 p-3 space-y-1">
            <p className="font-semibold">Reverse Proxy / Gateway</p>
            <p className="text-muted-foreground">
              {infra.nginx_routes?.length ? `${infra.nginx_routes.length} Nginx proxy rule(s)` : "Direct / cloud ingress"}
            </p>
          </div>
          <div className="rounded-lg bg-secondary/50 p-3 space-y-1">
            <p className="font-semibold">CI/CD Workflows</p>
            <p className="text-muted-foreground">
              {infra.ci_workflows?.length ? infra.ci_workflows.join(", ") : "No .github/workflows detected"}
            </p>
          </div>
        </div>
      </Card>

      {/* 9-Part Contextual Technology Intelligence Cards */}
      <div className="space-y-4">
        <h2 className="text-base font-semibold flex items-center gap-2">
          <Cpu className="h-4 w-4 text-primary" />
          Technology Choices, Trade-offs & Alternatives ({techList.length})
        </h2>

        <div className="grid gap-4 lg:grid-cols-2">
          {techList.map((t) => (
            <Card key={t.technology} className="p-5 space-y-3.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold">{t.technology}</h3>
                    <Badge variant="secondary">{t.category}</Badge>
                    <Badge
                      variant={t.rationale_status === "documented_and_verified" ? "success" : "outline"}
                      className="text-[10px]"
                    >
                      {t.rationale_status === "documented_and_verified" ? "Documented + Verified" : "Technical Interpretation"}
                    </Badge>
                  </div>
                  <p className="mt-1.5 text-xs text-foreground/90">{t.purpose_in_system}</p>
                </div>
              </div>

              <div className="rounded-lg bg-secondary/40 p-3 text-xs space-y-1">
                <p className="font-semibold text-foreground">Why Selected & Architectural Trade-off</p>
                <p className="text-muted-foreground">{t.why_selected}</p>
                <p className="text-muted-foreground pt-1">
                  <strong className="text-foreground">Trade-off:</strong> {t.trade_offs}
                </p>
              </div>

              <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
                <div className="space-y-1">
                  <p className="font-semibold text-emerald-600 dark:text-emerald-400 flex items-center gap-1">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Benefits
                  </p>
                  <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                    {(t.benefits || []).map((b: string, i: number) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </div>
                <div className="space-y-1">
                  <p className="font-semibold text-amber-600 dark:text-amber-400 flex items-center gap-1">
                    <AlertTriangle className="h-3.5 w-3.5" /> Limitations
                  </p>
                  <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                    {(t.limitations || []).map((l: string, i: number) => (
                      <li key={i}>{l}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="text-xs space-y-1 border-t border-border pt-2.5">
                <p className="text-muted-foreground">
                  <strong className="text-foreground">Alternatives:</strong> {(t.alternatives || []).join(" · ")}
                </p>
                <p className="text-muted-foreground">
                  <strong className="text-foreground">Potential Improvement:</strong> {t.potential_improvements}
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap gap-1">
                  {(t.where_used || []).slice(0, 3).map((fp: string) =>
                    fp.includes(".") || fp.includes("/") ? (
                      <button
                        key={fp}
                        type="button"
                        onClick={() => onOpenFile(fp)}
                        className="inline-flex items-center gap-1 rounded border border-border px-2 py-0.5 font-mono text-[10px] text-primary hover:border-primary"
                      >
                        <Code2 className="h-2.5 w-2.5" /> {fp}
                      </button>
                    ) : (
                      <Badge key={fp} variant="outline" className="text-[10px]">
                        {fp}
                      </Badge>
                    )
                  )}
                </div>
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() =>
                    onAskTutor(
                      `Why is ${t.technology} used in this project instead of ${t.alternatives?.[0] || "simpler alternatives"}?`,
                      "tech_alternatives"
                    )
                  }
                >
                  <Sparkles className="h-3 w-3" /> Compare Alternatives
                </Button>
              </div>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
