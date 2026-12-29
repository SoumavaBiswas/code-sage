"use client";

import React, { Suspense, useCallback, useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  ArrowRight,
  Blocks,
  BookOpen,
  Bookmark,
  Building2,
  Code2,
  Compass,
  Cpu,
  GitBranch,
  GitCompare,
  GraduationCap,
  Layers,
  MessageSquare,
  Network,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { api, Course, GlossaryEntry, Project } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, ProgressBar, Spinner } from "@/components/ui/primitives";
import { MermaidDiagram } from "@/components/MermaidDiagram";
import { LearnWorkspace } from "@/components/workspace/LearnWorkspace";
import { TutorPanel } from "@/components/workspace/TutorPanel";
import { CodeExplorerTab } from "@/components/workspace/CodeExplorerTab";
import { LearnMyChangesTab } from "@/components/workspace/LearnMyChangesTab";
import { ArchitectureExplorerView } from "@/components/system/ArchitectureExplorerView";
import { ArchitectureInfographic } from "@/components/system/ArchitectureInfographic";
import { DomainIntelligenceView } from "@/components/system/DomainIntelligenceView";
import { ServiceMapView } from "@/components/system/ServiceMapView";
import { WorkflowsView } from "@/components/system/WorkflowsView";
import { TechInfraView } from "@/components/system/TechInfraView";
import { DesignPatternsView } from "@/components/system/DesignPatternsView";
import { ArchitectureReviewView } from "@/components/system/ArchitectureReviewView";
import { cn, formatRelativeDate } from "@/lib/utils";

type WorkspaceTab =
  | "overview"
  | "domain"
  | "architecture"
  | "services"
  | "workflows"
  | "tech"
  | "patterns"
  | "explorer"
  | "review"
  | "learn"
  | "tutor"
  | "glossary"
  | "changes";

function ProjectWorkspaceContent() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const projectId = String(params.id);
  const { user, loading: authLoading } = useAuth();

  const [tab, setTab] = useState<WorkspaceTab>(
    (searchParams.get("tab") as WorkspaceTab) || "overview"
  );
  const [project, setProject] = useState<Project | null>(null);
  const [systemModel, setSystemModel] = useState<any | null>(null);
  const [course, setCourse] = useState<Course | null>(null);
  const [glossary, setGlossary] = useState<GlossaryEntry[]>([]);
  const [progress, setProgress] = useState<any | null>(null);
  const [privacy, setPrivacy] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [glossarySearch, setGlossarySearch] = useState("");
  const [explorerFile, setExplorerFile] = useState<string | null>(null);
  const [tutorTrigger, setTutorTrigger] = useState<{ prompt: string; action: string } | null>(null);
  const [reindexing, setReindexing] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const p = await api.getProject(projectId);
      setProject(p);
      if (p.status === "ready") {
        const [sm, c, g, pr] = await Promise.all([
          api.getSystemModel(projectId).catch(() => p.architecture_summary?.system_model || null),
          api.getCourse(projectId).catch(() => null),
          api.getGlossary(projectId).catch(() => []),
          api.getProgress(projectId).catch(() => null),
        ]);
        setSystemModel(sm);
        setCourse(c);
        setGlossary(g);
        setProgress(pr);
      }
    } catch {
      router.push("/projects");
    } finally {
      setLoading(false);
    }
  }, [projectId, router]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) {
      loadAll();
      api.privacyStatus().then(setPrivacy).catch(() => {});
    }
  }, [user, authLoading, loadAll, router]);

  // Poll while indexing is in progress
  useEffect(() => {
    if (!project || project.status !== "indexing") return;
    const timer = setInterval(async () => {
      try {
        const st = await api.indexStatus(projectId);
        setProject((prev) =>
          prev
            ? {
                ...prev,
                status: st.status,
                index_stage: st.stage,
                index_progress: st.progress,
                index_error: st.error,
              }
            : prev
        );
        if (st.status === "ready" || st.status === "error") {
          clearInterval(timer);
          loadAll();
        }
      } catch {
        clearInterval(timer);
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [project?.status, projectId, loadAll]);

  const handleIndex = async (incremental: boolean) => {
    setReindexing(true);
    try {
      await api.triggerIndex(projectId, incremental);
      setProject((prev) =>
        prev ? { ...prev, status: "indexing", index_progress: 5, index_stage: "Starting analysis..." } : prev
      );
    } finally {
      setReindexing(false);
    }
  };

  const handleToggleBookmarkGlossary = async (entry: GlossaryEntry) => {
    await api.createBookmark({
      project_id: projectId,
      item_type: "glossary",
      item_id: entry.id,
      title: entry.term,
      notes: entry.beginner_definition,
    });
    setGlossary((prev) => prev.map((g) => (g.id === entry.id ? { ...g, is_bookmarked: true } : g)));
  };

  const openFileInExplorer = (filePath: string) => {
    setExplorerFile(filePath);
    setTab("explorer");
  };

  const askTutorInTab = (prompt: string, action = "question") => {
    setTutorTrigger({ prompt, action });
    setTab("tutor");
  };

  if (authLoading || loading || !project) {
    return (
      <AppShell>
        <Spinner label="Loading system knowledge workspace..." />
      </AppShell>
    );
  }

  const TABS: Array<{ id: WorkspaceTab; label: string; icon: any; count?: number }> = [
    { id: "overview", label: "Project Overview", icon: Compass },
    { id: "domain", label: "Domain Knowledge", icon: Building2, count: systemModel?.domain_intelligence?.concepts?.length },
    { id: "architecture", label: "Architecture", icon: Layers, count: systemModel?.components?.length },
    { id: "services", label: "Service Map", icon: Network, count: systemModel?.service_map?.services?.length },
    { id: "workflows", label: "Workflows", icon: Workflow, count: systemModel?.workflows?.length },
    { id: "tech", label: "Tech & Infra", icon: Cpu, count: systemModel?.technology_intelligence?.length },
    { id: "patterns", label: "Design Patterns", icon: Blocks, count: systemModel?.design_patterns?.length },
    { id: "explorer", label: "Repository", icon: Code2 },
    { id: "review", label: "Arch Review", icon: ShieldAlert, count: systemModel?.architecture_review?.length },
    { id: "learn", label: "Learning Path", icon: GraduationCap },
    { id: "tutor", label: "KT Tutor", icon: MessageSquare },
    { id: "glossary", label: "Glossary", icon: BookOpen },
    { id: "changes", label: "Learn My Changes", icon: GitCompare },
  ];

  const filteredGlossary = glossary.filter(
    (g) =>
      !glossarySearch.trim() ||
      g.term.toLowerCase().includes(glossarySearch.toLowerCase()) ||
      g.beginner_definition.toLowerCase().includes(glossarySearch.toLowerCase())
  );

  const bizCtx = systemModel?.business_context;

  return (
    <AppShell>
      <div className="flex flex-col min-h-screen">
        {/* Top Project Bar */}
        <div className="border-b border-border bg-card/70 px-6 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="truncate text-xl font-bold tracking-tight">{project.name}</h1>
                <Badge
                  variant={
                    project.status === "ready"
                      ? "success"
                      : project.status === "error"
                      ? "danger"
                      : "warning"
                  }
                >
                  {project.status}
                </Badge>
                {systemModel?.architecture_style && (
                  <Badge variant="secondary">{systemModel.architecture_style}</Badge>
                )}
              </div>
              <p className="mt-0.5 truncate text-xs text-muted-foreground">
                {project.source_url || project.local_path} · {project.repositories.length} repo(s) ·{" "}
                Last analyzed {formatRelativeDate(project.last_indexed_at)}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <Button
                size="sm"
                variant="outline"
                loading={reindexing || project.status === "indexing"}
                onClick={() => handleIndex(true)}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Rescan Changes
              </Button>
              <Button
                size="sm"
                variant="secondary"
                loading={reindexing || project.status === "indexing"}
                onClick={() => handleIndex(false)}
              >
                Re-Analyze Full
              </Button>
            </div>
          </div>

          {project.status === "indexing" && (
            <div className="mb-3 rounded-lg border border-primary/30 bg-primary/8 p-3 space-y-1.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-medium text-primary">
                  {project.index_stage || "Analyzing system architecture..."}
                </span>
                <span className="font-mono text-muted-foreground">{project.index_progress}%</span>
              </div>
              <ProgressBar value={project.index_progress} />
            </div>
          )}

          {project.status === "error" && (
            <div className="mb-3 flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <p className="font-semibold">Analysis failed</p>
                <p>{project.index_error}</p>
              </div>
            </div>
          )}

          {/* Primary Engineering Knowledge Platform Navigation */}
          <div className="flex gap-1 overflow-x-auto">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = tab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={cn(
                    "inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-xs font-medium whitespace-nowrap transition-colors",
                    active
                      ? "border-primary text-primary"
                      : "border-transparent text-muted-foreground hover:text-foreground"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                  {typeof t.count === "number" && t.count > 0 && (
                    <span className="rounded-full bg-secondary px-1.5 py-0.2 text-[10px] text-muted-foreground">
                      {t.count}
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {/* Workspace Content */}
        <div className="flex-1 p-5 lg:p-6">
          {/* 1. PROJECT OVERVIEW */}
          {tab === "overview" && (
            <div className="mx-auto max-w-6xl space-y-6">
              {project.status !== "ready" ? (
                <Card className="p-8 text-center text-sm text-muted-foreground">
                  {project.status === "indexing"
                    ? "Building the connected System Knowledge Model (business context, architecture, service map, workflows, tech rationale, design patterns, and architecture review)..."
                    : "Run analysis on this project to generate its System Knowledge Model."}
                </Card>
              ) : (
                <>
                  {/* Concise Executive System Understanding */}
                  <div className="grid gap-6 lg:grid-cols-3">
                    <Card className="lg:col-span-2 p-6 space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h2 className="text-base font-semibold">System Purpose & Business Context</h2>
                        {bizCtx?.purpose_source && (
                          <Badge variant={bizCtx.purpose_source === "documented" ? "success" : "outline"} className="capitalize">
                            {bizCtx.purpose_source}
                          </Badge>
                        )}
                      </div>
                      <p className="text-sm text-foreground/90 leading-relaxed">
                        {bizCtx?.product_purpose || project.architecture_summary?.purpose}
                      </p>

                      {bizCtx?.core_capabilities?.length > 0 && (
                        <div className="space-y-1.5">
                          <p className="text-xs font-semibold text-muted-foreground">Core Capabilities & Entry Workflows</p>
                          <div className="flex flex-wrap gap-1.5">
                            {bizCtx.core_capabilities.map((cap: string) => (
                              <button
                                key={cap}
                                type="button"
                                onClick={() => setTab("workflows")}
                                className="rounded-md border border-border bg-secondary/50 px-2.5 py-1 font-mono text-xs text-foreground hover:border-primary hover:text-primary"
                              >
                                {cap}
                              </button>
                            ))}
                          </div>
                        </div>
                      )}

                      {(systemModel?.architecture_blueprint || systemModel?.architecture_mermaid || course?.architecture_diagram_mermaid) && (
                        <div className="space-y-2 pt-1">
                          <div className="flex items-center justify-between">
                            <p className="text-xs font-semibold text-muted-foreground">Verified System Architecture</p>
                            <button
                              type="button"
                              onClick={() => setTab("architecture")}
                              className="inline-flex items-center gap-1 text-xs text-primary hover:underline"
                            >
                              Full Layered Explorer <ArrowRight className="h-3 w-3" />
                            </button>
                          </div>
                          {systemModel?.architecture_blueprint ? (
                            <ArchitectureInfographic
                              systemModel={systemModel}
                              onOpenFile={openFileInExplorer}
                              onAskTutor={askTutorInTab}
                              variant="compact"
                            />
                          ) : (
                            <MermaidDiagram
                              chart={systemModel?.architecture_mermaid || course?.architecture_diagram_mermaid || ""}
                            />
                          )}
                        </div>
                      )}
                    </Card>

                    {/* Right Column: Start KT + System Jump Cards */}
                    <div className="space-y-4">
                      <Card className="p-5 space-y-3 border-primary/25 bg-primary/5">
                        <h3 className="text-sm font-semibold">Interactive KT Learning Path</h3>
                        <div className="flex items-baseline justify-between">
                          <span className="text-2xl font-bold">{progress?.completion_percent ?? 0}%</span>
                          <span className="text-xs text-muted-foreground">
                            {progress?.completed_lessons ?? 0}/{progress?.total_lessons ?? 0} sessions
                          </span>
                        </div>
                        <ProgressBar value={progress?.completion_percent ?? 0} />
                        <Button className="w-full" onClick={() => setTab("learn")}>
                          <GraduationCap className="h-4 w-4" />
                          {progress?.completed_lessons ? "Continue Guided KT" : "Start Interactive KT"}
                        </Button>
                      </Card>

                      {/* Quick Comprehension Exploration Links */}
                      <Card className="p-4 divide-y divide-border text-xs">
                        {[
                          { label: "Architecture Components", val: `${systemModel?.components?.length || 0} components`, to: "architecture" as WorkspaceTab },
                          { label: "Service Dependencies", val: `${systemModel?.service_map?.services?.length || 0} services`, to: "services" as WorkspaceTab },
                          { label: "End-to-End Workflows", val: `${systemModel?.workflows?.length || 0} traced flows`, to: "workflows" as WorkspaceTab },
                          { label: "Tech & Infra Rationale", val: `${systemModel?.technology_intelligence?.length || 0} technologies`, to: "tech" as WorkspaceTab },
                          { label: "Verified Design Patterns", val: `${systemModel?.design_patterns?.length || 0} patterns`, to: "patterns" as WorkspaceTab },
                          { label: "Architecture Review", val: `${systemModel?.architecture_review?.length || 0} findings`, to: "review" as WorkspaceTab },
                        ].map((row) => (
                          <button
                            key={row.to}
                            type="button"
                            onClick={() => setTab(row.to)}
                            className="flex w-full items-center justify-between py-2.5 text-left hover:text-primary transition-colors"
                          >
                            <span className="font-medium">{row.label}</span>
                            <span className="inline-flex items-center gap-1 text-muted-foreground">
                              {row.val} <ArrowRight className="h-3 w-3" />
                            </span>
                          </button>
                        ))}
                      </Card>

                      {privacy && (
                        <Card className="p-4 space-y-1.5 text-xs">
                          <div className="flex items-center gap-1.5 font-semibold text-emerald-600 dark:text-emerald-400">
                            <ShieldCheck className="h-4 w-4" />
                            Model & Privacy Transparency
                          </div>
                          <p className="text-muted-foreground leading-relaxed">{privacy.source_code_handling}</p>
                        </Card>
                      )}
                    </div>
                  </div>

                  {/* Connected Repositories */}
                  <Card className="p-5 space-y-3">
                    <h3 className="text-sm font-semibold">Connected Repositories ({project.repositories.length})</h3>
                    <div className="divide-y divide-border">
                      {project.repositories.map((repo) => (
                        <div key={repo.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
                          <div>
                            <div className="flex items-center gap-2">
                              <span className="font-semibold text-sm">{repo.name}</span>
                              {repo.primary_language && <Badge variant="secondary">{repo.primary_language}</Badge>}
                              {repo.is_submodule && <Badge variant="warning">Submodule</Badge>}
                              {repo.is_excluded && <Badge variant="outline">Excluded</Badge>}
                            </div>
                            <p className="mt-0.5 text-muted-foreground flex items-center gap-2">
                              <span className="inline-flex items-center gap-1">
                                <GitBranch className="h-3 w-3" /> {repo.current_branch || repo.default_branch}
                              </span>
                              {repo.commit_sha && <span>SHA {repo.commit_sha.slice(0, 7)}</span>}
                              <span>{repo.file_count} files</span>
                            </p>
                          </div>
                          <Button
                            size="xs"
                            variant="outline"
                            onClick={async () => {
                              await api.updateRepository(projectId, repo.id, {
                                is_excluded: !repo.is_excluded,
                              });
                              loadAll();
                            }}
                          >
                            {repo.is_excluded ? "Include Repo" : "Exclude Repo"}
                          </Button>
                        </div>
                      ))}
                    </div>
                  </Card>
                </>
              )}
            </div>
          )}

          {/* 1b. DOMAIN KNOWLEDGE */}
          {tab === "domain" &&
            (systemModel ? (
              <DomainIntelligenceView
                projectId={projectId}
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
                onRefreshSystemModel={async () => {
                  const sm = await api.getSystemModel(projectId, false);
                  setSystemModel(sm);
                }}
              />
            ) : (
              <Spinner label="Loading Industry & Business Domain Intelligence..." />
            ))}

          {/* 2. ARCHITECTURE EXPLORER */}
          {tab === "architecture" &&
            (systemModel ? (
              <ArchitectureExplorerView
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
              />
            ) : (
              <Spinner label="Loading Architecture Explorer..." />
            ))}

          {/* 3. SERVICE MAP */}
          {tab === "services" &&
            (systemModel ? (
              <ServiceMapView systemModel={systemModel} onAskTutor={askTutorInTab} />
            ) : (
              <Spinner label="Loading Service Map..." />
            ))}

          {/* 4. WORKFLOWS */}
          {tab === "workflows" &&
            (systemModel ? (
              <WorkflowsView
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
              />
            ) : (
              <Spinner label="Loading Workflows..." />
            ))}

          {/* 5. TECHNOLOGY & INFRASTRUCTURE */}
          {tab === "tech" &&
            (systemModel ? (
              <TechInfraView
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
              />
            ) : (
              <Spinner label="Loading Technology Intelligence..." />
            ))}

          {/* 6. DESIGN PATTERNS */}
          {tab === "patterns" &&
            (systemModel ? (
              <DesignPatternsView
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
              />
            ) : (
              <Spinner label="Loading Design Patterns..." />
            ))}

          {/* 7. REPOSITORY EXPLORER */}
          {tab === "explorer" && (
            <CodeExplorerTab
              projectId={projectId}
              initialFilePath={explorerFile}
              onAskTutor={(prompt) => askTutorInTab(prompt, "line_by_line")}
            />
          )}

          {/* 8. ARCHITECTURE REVIEW */}
          {tab === "review" &&
            (systemModel ? (
              <ArchitectureReviewView
                systemModel={systemModel}
                onOpenFile={openFileInExplorer}
                onAskTutor={askTutorInTab}
              />
            ) : (
              <Spinner label="Loading Architecture Review..." />
            ))}

          {/* 9. INTERACTIVE LEARNING PATH */}
          {tab === "learn" &&
            (!course ? (
              <Card className="p-8 text-center text-sm text-muted-foreground">
                Learning Path will appear here as soon as analysis finishes.
              </Card>
            ) : (
              <LearnWorkspace
                projectId={projectId}
                course={course}
                glossary={glossary}
                initialLessonId={searchParams.get("lesson")}
                defaultDifficulty={user?.default_difficulty || "beginner"}
                onCourseUpdated={loadAll}
                onOpenFile={openFileInExplorer}
              />
            ))}

          {/* 10. KT TUTOR */}
          {tab === "tutor" && (
            <div className="mx-auto max-w-4xl h-[calc(100vh-10rem)] rounded-xl border border-border overflow-hidden">
              <TutorPanel
                projectId={projectId}
                difficultyMode={user?.default_difficulty || "beginner"}
                initialPrompt={tutorTrigger?.prompt || null}
                initialAction={tutorTrigger?.action || "question"}
                onClearInitialPrompt={() => setTutorTrigger(null)}
                onOpenFile={openFileInExplorer}
              />
            </div>
          )}

          {/* 11. GLOSSARY */}
          {tab === "glossary" && (
            <div className="mx-auto max-w-5xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-semibold">Project Domain Glossary</h2>
                  <p className="text-xs text-muted-foreground">
                    Verified business entities and workflows in `{project.name}`.
                  </p>
                </div>
                <div className="relative w-full sm:w-72">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                  <Input
                    className="pl-9"
                    placeholder="Search terms…"
                    value={glossarySearch}
                    onChange={(e) => setGlossarySearch(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                {filteredGlossary.map((g) => (
                  <Card key={g.id} className="p-5 space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-base font-semibold">{g.term}</h3>
                        <div className="mt-1 flex flex-wrap gap-1.5">
                          <Badge variant="outline">
                            {g.domain || g.category.replace("_", " ")}
                          </Badge>
                          {g.definition_source === "industry_standard_disambiguated" && (
                            <Badge variant="success" className="text-[10px]">
                              Industry Disambiguated
                            </Badge>
                          )}
                        </div>
                      </div>
                      <Button size="xs" variant="ghost" onClick={() => handleToggleBookmarkGlossary(g)}>
                        <Bookmark className={cn("h-4 w-4", g.is_bookmarked && "fill-primary text-primary")} />
                      </Button>
                    </div>
                    <div className="space-y-1">
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-primary">
                        Real-World Meaning
                      </p>
                      <p className="text-sm text-foreground/90">{g.real_world_meaning || g.beginner_definition}</p>
                    </div>
                    <div className="rounded-lg bg-secondary/50 p-3 text-xs text-foreground/85">
                      <strong>Practical Example:</strong> {g.practical_example}
                    </div>
                    <div className="space-y-1 text-xs">
                      <p className="font-semibold text-foreground">Application Representation</p>
                      <p className="text-muted-foreground">{g.application_representation || g.technical_definition}</p>
                    </div>
                    {g.ambiguity_note && (
                      <p className="rounded-md border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-800 dark:text-amber-300">
                        {g.ambiguity_note}
                      </p>
                    )}
                    {g.related_terms.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1 text-[11px]">
                        <span className="text-muted-foreground font-medium">Related:</span>
                        {g.related_terms.slice(0, 6).map((rt) => (
                          <Badge key={rt} variant="secondary" className="text-[10px]">
                            {rt}
                          </Badge>
                        ))}
                      </div>
                    )}
                    {g.code_references.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {g.code_references.map((ref, idx) => (
                          <button
                            key={idx}
                            type="button"
                            onClick={() => openFileInExplorer(ref.file_path)}
                            className="rounded border border-border bg-background px-2 py-0.5 font-mono text-[11px] text-primary hover:border-primary"
                          >
                            {ref.file_path}
                            {ref.symbol ? ` · ${ref.symbol}` : ""}
                          </button>
                        ))}
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            </div>
          )}

          {/* 12. LEARN MY CHANGES */}
          {tab === "changes" && <LearnMyChangesTab projectId={projectId} />}
        </div>
      </div>
    </AppShell>
  );
}

export default function ProjectWorkspacePage() {
  return (
    <Suspense fallback={<Spinner label="Loading workspace..." />}>
      <ProjectWorkspaceContent />
    </Suspense>
  );
}
