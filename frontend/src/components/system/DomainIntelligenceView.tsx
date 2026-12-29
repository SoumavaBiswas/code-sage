"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookMarked,
  Building2,
  Code2,
  Database,
  ExternalLink,
  Globe,
  RefreshCw,
  Search,
  Sparkles,
  Wrench,
} from "lucide-react";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { api } from "@/lib/api";

function authorityBadgeVariant(rank: number): "success" | "default" | "secondary" | "outline" {
  if (rank <= 2) return "success";
  if (rank <= 4) return "default";
  if (rank === 5) return "secondary";
  return "outline";
}

export function DomainIntelligenceView({
  projectId,
  systemModel,
  onOpenFile,
  onAskTutor,
  onRefreshSystemModel,
}: {
  projectId: string;
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
  onRefreshSystemModel?: () => Promise<void>;
}) {
  const domIntel = systemModel?.domain_intelligence || {
    industry: {},
    industry_workflows: [],
    concepts: [],
    research_metadata: {},
  };
  const industry = domIntel.industry || {};
  const industryWorkflows: any[] = domIntel.industry_workflows || [];
  const concepts: any[] = domIntel.concepts || [];
  const meta = domIntel.research_metadata || {};

  const [query, setQuery] = useState("");
  const [selectedSlug, setSelectedSlug] = useState<string | null>(concepts[0]?.slug || null);
  const [refreshing, setRefreshing] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return concepts;
    return concepts.filter(
      (c) =>
        String(c.term || "").toLowerCase().includes(q) ||
        String(c.real_world_meaning || "").toLowerCase().includes(q) ||
        String(c.application_representation || "").toLowerCase().includes(q) ||
        (c.related_concepts || []).some((r: string) => r.toLowerCase().includes(q))
    );
  }, [concepts, query]);

  const active = filtered.find((c) => c.slug === selectedSlug) || filtered[0] || null;
  const activeInd = active?.industry_knowledge || {};
  const activeProj = active?.project_knowledge || {};
  const activeSources: any[] = activeInd.sources || active?.sources || [];

  const handleRefreshResearch = async () => {
    setRefreshing(true);
    try {
      await api.triggerDomainResearch(projectId);
      if (onRefreshSystemModel) {
        await onRefreshSystemModel();
      }
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Industry Context & Autonomous Web Research Telemetry Banner */}
      <Card className="p-5 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1 max-w-3xl">
            <div className="flex flex-wrap items-center gap-2">
              <Building2 className="h-4 w-4 text-primary" />
              <h2 className="text-base font-semibold">
                Business Domain: {industry.primary_domain || "Ambiguous / General"}
              </h2>
              <Badge
                variant={
                  industry.confidence === "high"
                    ? "success"
                    : industry.confidence === "medium"
                    ? "default"
                    : "warning"
                }
              >
                {industry.confidence || "inferred"} confidence
              </Badge>
              {industry.geography && (
                <Badge variant="outline" className="text-[11px]">
                  Jurisdiction: {industry.geography}
                </Badge>
              )}
            </div>
            <p className="text-sm text-muted-foreground leading-relaxed">
              {industry.domain_description ||
                "External industry research paired with repository evidence—separating real-world business knowledge from code implementation."}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="outline" loading={refreshing} onClick={handleRefreshResearch}>
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh Web Research
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() =>
                onAskTutor(
                  `Explain the real-world ${industry.primary_domain || "business"} industry behind this project first, citing researched concepts, and then explain which parts this software actually implements.`,
                  "explain_domain"
                )
              }
            >
              <Sparkles className="h-3.5 w-3.5" />
              Domain Briefing
            </Button>
          </div>
        </div>

        {/* Research Telemetry Strip */}
        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-background/70 px-3 py-2 text-xs text-muted-foreground">
          <span className="inline-flex items-center gap-1 font-medium text-foreground">
            <Globe className="h-3.5 w-3.5 text-primary" />
            Autonomous Research:
          </span>
          <Badge variant="secondary" className="text-[10px]">
            {meta.provider || "open_authoritative_web"}
          </Badge>
          <span>· {meta.total_sources_cited ?? 0} authoritative source(s) cited</span>
          <span className="inline-flex items-center gap-1">
            · <Database className="h-3 w-3" /> {meta.cache_hits ?? 0} KB cache hit(s) / {meta.live_web_searches ?? 0} live search(es)
          </span>
          {(industry.evidence_signals || []).length > 0 && (
            <span className="truncate">
              · Signals: {(industry.evidence_signals || []).slice(0, 5).join(", ")}
            </span>
          )}
        </div>

        {industry.ambiguity_note && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-300">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{industry.ambiguity_note}</span>
          </div>
        )}
      </Card>

      {/* Real-World Industry Workflows vs. Implemented Software */}
      {industryWorkflows.length > 0 && (
        <Card className="p-5 space-y-3">
          <div>
            <h3 className="text-sm font-semibold">Real-World Industry Processes vs. Implemented Software</h3>
            <p className="text-xs text-muted-foreground">
              Industry operations researched externally are kept strictly separate from workflows observed in this repository.
            </p>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {industryWorkflows.slice(0, 4).map((wf, idx) => (
              <div key={idx} className="rounded-lg border border-border bg-background/60 p-3.5 space-y-2 text-xs">
                <p className="font-semibold text-foreground">{wf.workflow_name}</p>
                <p className="text-muted-foreground leading-relaxed">{wf.industry_process}</p>
                {wf.implemented_in_project?.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    <span className="font-medium text-foreground">Observed in code:</span>
                    {wf.implemented_in_project.map((w: string) => (
                      <Badge key={w} variant="success" className="text-[10px]">
                        {w}
                      </Badge>
                    ))}
                  </div>
                )}
                <p className="text-[11px] italic text-muted-foreground">{wf.not_observed_note}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Concept List + Strict 3-Layer Inspector */}
      {concepts.length === 0 ? (
        <Card className="p-8 text-center text-sm text-muted-foreground">
          No domain concepts have been researched yet. Click <strong>Refresh Web Research</strong> to analyze this project&apos;s industry.
        </Card>
      ) : (
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left: Discovered Business Concepts */}
          <Card className="p-4 lg:col-span-4 space-y-3 h-fit">
            <div className="relative">
              <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                className="pl-9"
                placeholder="Search domain concepts…"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </div>

            <div className="space-y-1.5 max-h-[650px] overflow-y-auto pr-1">
              {filtered.map((c) => {
                const isSelected = active?.slug === c.slug;
                const srcCount = (c.sources || c.industry_knowledge?.sources || []).length;
                return (
                  <button
                    key={c.slug}
                    type="button"
                    onClick={() => setSelectedSlug(c.slug)}
                    className={`w-full rounded-lg border p-3 text-left transition-colors ${
                      isSelected
                        ? "border-primary bg-primary/10"
                        : "border-border bg-background/60 hover:bg-secondary/50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm">{c.term}</span>
                      <Badge variant={srcCount > 0 ? "success" : "warning"} className="text-[10px] py-0">
                        {srcCount > 0 ? `${srcCount} src` : "Verify"}
                      </Badge>
                    </div>
                    <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
                      {c.real_world_meaning}
                    </p>
                  </button>
                );
              })}
            </div>
          </Card>

          {/* Right: 3-Layer Separation (Industry Knowledge | Project Knowledge | Engineering Interpretation) */}
          {active && (
            <div className="lg:col-span-8 space-y-4">
              <Card className="p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <BookMarked className="h-4 w-4 text-primary" />
                      <h3 className="text-lg font-bold">{active.term}</h3>
                      <Badge variant="outline">{active.domain}</Badge>
                      {active.cache_status && (
                        <Badge variant="secondary" className="text-[10px]">
                          {active.cache_status === "cache_hit"
                            ? "KB Cache Hit"
                            : active.cache_status === "live_web_research"
                            ? "Live Web Research"
                            : active.cache_status}
                        </Badge>
                      )}
                    </div>
                    {active.retrieved_at && (
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        Researched: {new Date(active.retrieved_at).toLocaleString()}
                      </p>
                    )}
                  </div>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      onAskTutor(
                        `Explain "${active.term}" in ${active.domain}: first its real-world industry meaning and workflow, then how this repository actually implements it.`,
                        "explain_domain"
                      )
                    }
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Teach Me This Concept
                  </Button>
                </div>

                {active.ambiguity_note && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-800 dark:text-amber-300">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{active.ambiguity_note}</span>
                  </div>
                )}

                {/* LAYER 1: INDUSTRY KNOWLEDGE (External Web Research) */}
                <div className="rounded-xl border border-primary/25 bg-primary/5 p-4 space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-semibold uppercase tracking-wide text-primary flex items-center gap-1.5">
                      <Globe className="h-3.5 w-3.5" />
                      Layer 1 — Industry Knowledge (Real-World External Research)
                    </p>
                    {typeof activeInd.confidence === "number" && (
                      <Badge variant="outline" className="text-[10px]">
                        Confidence {Math.round(activeInd.confidence * 100)}%
                      </Badge>
                    )}
                  </div>

                  <p className="text-sm leading-relaxed text-foreground">
                    {activeInd.real_world_definition || active.real_world_meaning}
                  </p>

                  {activeInd.real_world_workflow && (
                    <div className="rounded-lg border border-border bg-background/80 p-3 text-xs space-y-1">
                      <p className="font-semibold text-foreground">Real-World Industry Process</p>
                      <p className="text-muted-foreground leading-relaxed">{activeInd.real_world_workflow}</p>
                    </div>
                  )}

                  {activeSources.length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
                        Authoritative Research Sources
                      </p>
                      <div className="space-y-1.5">
                        {activeSources.map((src: any, idx: number) => (
                          <a
                            key={idx}
                            href={src.url}
                            target="_blank"
                            rel="noreferrer"
                            className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background/90 px-3 py-2 text-xs hover:border-primary transition-colors"
                          >
                            <div className="min-w-0">
                              <p className="font-medium text-foreground truncate">{src.title || src.url}</p>
                              <p className="text-[11px] text-muted-foreground truncate">{src.url}</p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <Badge variant={authorityBadgeVariant(src.authority_rank || 6)} className="text-[10px]">
                                {src.authority_label || "Source"}
                              </Badge>
                              <ExternalLink className="h-3.5 w-3.5 text-muted-foreground" />
                            </div>
                          </a>
                        ))}
                      </div>
                    </div>
                  )}
                </div>

                {/* LAYER 2: PROJECT KNOWLEDGE (Repository Implementation) */}
                <div className="rounded-xl border border-border bg-background/70 p-4 space-y-3">
                  <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground flex items-center gap-1.5">
                    <Code2 className="h-3.5 w-3.5" />
                    Layer 2 — Project Knowledge (How This Codebase Implements It)
                  </p>
                  <p className="text-sm text-foreground/95">
                    {activeProj.application_representation || active.application_representation}
                  </p>

                  {activeProj.implemented_workflow_parts?.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 text-xs">
                      {activeProj.implemented_workflow_parts.map((p: string, i: number) => (
                        <Badge key={i} variant="success" className="text-[10px]">
                          Observed: {p}
                        </Badge>
                      ))}
                    </div>
                  )}

                  {activeProj.unimplemented_industry_parts?.length > 0 && (
                    <p className="text-[11px] text-muted-foreground border-l-2 border-amber-500/50 pl-3">
                      {activeProj.unimplemented_industry_parts[0]}
                    </p>
                  )}

                  {/* Concept -> Code Bridge */}
                  {active.concept_to_code_chain && (
                    <div className="pt-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mb-1.5">
                        Concept → Code Lineage
                      </p>
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <span className="rounded-md bg-primary/15 px-2.5 py-1 font-medium text-primary">
                          {active.concept_to_code_chain.real_world_concept}
                        </span>
                        <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />
                        <span className="rounded-md bg-secondary px-2.5 py-1">
                          {active.concept_to_code_chain.software_component}
                        </span>
                        <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />
                        <span className="rounded-md bg-secondary px-2.5 py-1 font-mono text-[11px]">
                          {active.concept_to_code_chain.data_model}
                        </span>
                        {active.concept_to_code_chain.file_path && (
                          <>
                            <ArrowRight className="h-3.5 w-3.5 text-muted-foreground" />
                            <button
                              type="button"
                              onClick={() => onOpenFile(active.concept_to_code_chain.file_path)}
                              className="inline-flex items-center gap-1 rounded-md border border-primary/40 bg-background px-2.5 py-1 font-mono text-[11px] text-primary hover:bg-primary/10"
                            >
                              <Code2 className="h-3 w-3" />
                              {active.concept_to_code_chain.repository_implementation}
                            </button>
                          </>
                        )}
                      </div>
                    </div>
                  )}
                </div>

                {/* LAYER 3: ENGINEERING INTERPRETATION */}
                <div className="rounded-xl border border-border bg-secondary/35 p-4 space-y-2 text-xs">
                  <p className="font-semibold uppercase tracking-wide text-muted-foreground flex items-center gap-1.5">
                    <Wrench className="h-3.5 w-3.5" />
                    Layer 3 — Engineering Interpretation &amp; Assumptions
                  </p>
                  <p className="text-sm text-foreground/90">
                    {active.engineering_interpretation ||
                      "Verify domain invariants, validation boundaries, and audit requirements with the owning team."}
                  </p>
                  {(active.assumptions_to_confirm || []).length > 0 && (
                    <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground pt-1">
                      {active.assumptions_to_confirm.map((a: string, i: number) => (
                        <li key={i}>{a}</li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Related Concepts */}
                {(active.related_concepts || []).length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-xs pt-1">
                    <span className="font-medium text-muted-foreground">Related industry concepts:</span>
                    {active.related_concepts.map((rc: string) => (
                      <button
                        key={rc}
                        type="button"
                        onClick={() => {
                          const target = concepts.find((c) => c.term.toLowerCase() === rc.toLowerCase());
                          if (target) setSelectedSlug(target.slug);
                          else
                            onAskTutor(
                              `Explain how "${rc}" relates to "${active.term}" in ${active.domain}.`,
                              "explain_domain"
                            );
                        }}
                        className="rounded-full border border-border bg-secondary/60 px-2.5 py-0.5 hover:border-primary hover:text-primary"
                      >
                        {rc}
                      </button>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
