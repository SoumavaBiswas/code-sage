"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { FolderGit2, Github, HardDrive, Plus, Trash2, Building2 } from "lucide-react";
import { api, Project } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, EmptyState, ProgressBar, Spinner } from "@/components/ui/primitives";
import { formatRelativeDate } from "@/lib/utils";

export default function ProjectsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      setProjects(await api.listProjects());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) load();
  }, [user, authLoading, router]);

  const handleDelete = async (e: React.MouseEvent, id: string, name: string) => {
    e.stopPropagation();
    if (!confirm(`Delete learning project "${name}" and its curriculum?`)) return;
    await api.deleteProject(id);
    setProjects((prev) => prev.filter((p) => p.id !== id));
  };

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6 p-6 lg:p-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">My Learning Projects</h1>
            <p className="text-sm text-muted-foreground">
              Each project maintains its own codebase index, curriculum, glossary, and learning history.
            </p>
          </div>
          <Button onClick={() => router.push("/projects/new")}>
            <Plus className="h-4 w-4" />
            New Project
          </Button>
        </div>

        {loading ? (
          <Spinner label="Loading projects..." />
        ) : projects.length === 0 ? (
          <EmptyState
            icon={<FolderGit2 className="h-6 w-6" />}
            title="No learning projects yet"
            description="Connect a GitHub repository, a GitHub organization, or a local workspace folder to generate your first interactive course."
            action={
              <Button onClick={() => router.push("/projects/new")}>
                <Plus className="h-4 w-4" />
                Connect Codebase
              </Button>
            }
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {projects.map((p) => {
              const pct = p.lesson_count ? Math.round((p.completed_lesson_count / p.lesson_count) * 100) : 0;
              const SourceIcon =
                p.source_type === "github_repo"
                  ? Github
                  : p.source_type === "github_org"
                  ? Building2
                  : HardDrive;
              return (
                <Card
                  key={p.id}
                  onClick={() => router.push(`/projects/${p.id}`)}
                  className="group cursor-pointer p-5 flex flex-col justify-between transition-all hover:border-primary/50"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                          <SourceIcon className="h-4 w-4" />
                        </div>
                        <div className="min-w-0">
                          <h3 className="truncate font-semibold text-sm">{p.name}</h3>
                          <p className="text-xs text-muted-foreground">
                            {p.repositories.length} repo{p.repositories.length === 1 ? "" : "s"} · {p.entity_count} symbols
                          </p>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <Badge
                          variant={
                            p.status === "ready"
                              ? "success"
                              : p.status === "error"
                              ? "danger"
                              : "warning"
                          }
                        >
                          {p.status}
                        </Badge>
                        <button
                          onClick={(e) => handleDelete(e, p.id, p.name)}
                          className="rounded p-1 text-muted-foreground opacity-0 transition-opacity hover:bg-destructive/15 hover:text-destructive group-hover:opacity-100"
                          title="Delete project"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <p className="line-clamp-2 text-xs text-muted-foreground">
                      {p.description || p.source_url || p.local_path}
                    </p>

                    <div className="flex flex-wrap gap-1.5">
                      {(p.tech_stack?.frameworks || []).slice(0, 4).map((fw: string) => (
                        <Badge key={fw} variant="secondary" className="text-[11px]">
                          {fw}
                        </Badge>
                      ))}
                    </div>
                  </div>

                  <div className="mt-5 pt-3 border-t border-border space-y-2">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        {p.completed_lesson_count}/{p.lesson_count} lessons completed
                      </span>
                      <span>{pct}%</span>
                    </div>
                    <ProgressBar value={pct} />
                    <p className="text-[11px] text-muted-foreground">
                      Indexed {formatRelativeDate(p.last_indexed_at)}
                    </p>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
