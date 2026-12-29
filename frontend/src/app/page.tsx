"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  FolderGit2,
  GitBranch,
  PlayCircle,
  Plus,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, EmptyState, ProgressBar, Spinner } from "@/components/ui/primitives";
import { formatRelativeDate } from "@/lib/utils";

export default function DashboardPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) {
      api
        .dashboard()
        .then(setData)
        .catch(() => {})
        .finally(() => setLoading(false));
    }
  }, [user, authLoading, router]);

  if (authLoading || (!user && loading)) {
    return <Spinner label="Loading CodeSage..." />;
  }
  if (!user) return null;

  return (
    <AppShell>
      <div className="mx-auto max-w-6xl space-y-6 p-6 lg:p-8">
        {/* Header */}
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">
              Welcome back, {user.full_name || user.username}
            </h1>
            <p className="text-sm text-muted-foreground">
              Pick up your codebase curriculum right where you left off.
            </p>
          </div>
          <Button onClick={() => router.push("/projects/new")}>
            <Plus className="h-4 w-4" />
            New Learning Project
          </Button>
        </div>

        {loading ? (
          <Spinner label="Loading your learning dashboard..." />
        ) : !data || data.total_projects === 0 ? (
          <EmptyState
            icon={<Sparkles className="h-6 w-6" />}
            title="Connect your first codebase"
            description="Add a GitHub repository, a GitHub organization, or a local workspace folder containing multiple Git repositories. CodeSage will analyze the architecture and build your personalized course."
            action={
              <Button size="lg" onClick={() => router.push("/projects/new")}>
                <Plus className="h-4 w-4" />
                Connect a Repository or Local Workspace
              </Button>
            }
          />
        ) : (
          <>
            {/* Top metrics */}
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="p-4">
                <p className="text-xs font-medium text-muted-foreground">Overall Progress</p>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="text-2xl font-bold">{data.overall_progress_percent}%</span>
                  <span className="text-xs text-muted-foreground">
                    {data.completed_lessons}/{data.total_lessons} lessons
                  </span>
                </div>
                <ProgressBar value={data.overall_progress_percent} className="mt-3" />
              </Card>
              <Card className="p-4">
                <p className="text-xs font-medium text-muted-foreground">Active Projects</p>
                <p className="mt-2 text-2xl font-bold">{data.total_projects}</p>
                <p className="mt-1 text-xs text-muted-foreground">Independent curricula & glossaries</p>
              </Card>
              <Card className="p-4">
                <p className="text-xs font-medium text-muted-foreground">Concepts Due for Revision</p>
                <p className="mt-2 text-2xl font-bold">{data.concepts_needing_revision.length}</p>
                <p className="mt-1 text-xs text-muted-foreground">Spaced-repetition review queue</p>
              </Card>
              <Card className="p-4">
                <p className="text-xs font-medium text-muted-foreground">Connected Repositories</p>
                <p className="mt-2 text-2xl font-bold">{data.recently_connected_repositories.length}</p>
                <p className="mt-1 text-xs text-muted-foreground">AST-indexed source repositories</p>
              </Card>
            </div>

            {/* Continue Learning banner */}
            {data.continue_learning && (
              <Card className="border-primary/30 bg-gradient-to-r from-primary/10 via-card to-card p-5">
                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <Badge>Continue Learning</Badge>
                      <span className="text-xs text-muted-foreground">
                        {data.continue_learning.project_name} · {data.continue_learning.chapter_title}
                      </span>
                    </div>
                    <h2 className="text-lg font-semibold">{data.continue_learning.lesson_title}</h2>
                  </div>
                  <Button
                    onClick={() =>
                      router.push(
                        `/projects/${data.continue_learning.project_id}?tab=learn&lesson=${data.continue_learning.lesson_id}`
                      )
                    }
                  >
                    <PlayCircle className="h-4 w-4" />
                    Resume Lesson
                  </Button>
                </div>
              </Card>
            )}

            <div className="grid gap-6 lg:grid-cols-3">
              {/* Active Projects */}
              <div className="lg:col-span-2 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-base font-semibold">Active Projects</h2>
                  <Link href="/projects" className="text-xs font-medium text-primary hover:underline">
                    View all
                  </Link>
                </div>
                <div className="grid gap-3 sm:grid-cols-2">
                  {data.active_projects.map((p: any) => (
                    <Card
                      key={p.id}
                      onClick={() => router.push(`/projects/${p.id}`)}
                      className="cursor-pointer p-4 transition-colors hover:border-primary/50"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <h3 className="truncate font-semibold text-sm">{p.name}</h3>
                          <p className="mt-0.5 text-xs text-muted-foreground capitalize">
                            {p.source_type.replace("_", " ")}
                          </p>
                        </div>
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
                      </div>
                      <div className="mt-4 space-y-1.5">
                        <div className="flex justify-between text-xs text-muted-foreground">
                          <span>
                            {p.completed_lessons}/{p.total_lessons} lessons
                          </span>
                          <span>{p.progress_percent}%</span>
                        </div>
                        <ProgressBar value={p.progress_percent} />
                      </div>
                    </Card>
                  ))}
                </div>

                {/* Recent Activity */}
                <div className="pt-2 space-y-3">
                  <h2 className="text-base font-semibold">Recent Learning Activity</h2>
                  <Card className="divide-y divide-border">
                    {data.recent_activity.length === 0 ? (
                      <p className="p-4 text-xs text-muted-foreground">
                        Start a lesson in any indexed project to see your activity timeline here.
                      </p>
                    ) : (
                      data.recent_activity.map((act: any, idx: number) => (
                        <div
                          key={idx}
                          className="flex items-center justify-between px-4 py-3 text-sm hover:bg-secondary/40 cursor-pointer"
                          onClick={() =>
                            router.push(`/projects/${act.project_id}?tab=learn&lesson=${act.lesson_id}`)
                          }
                        >
                          <div className="flex items-center gap-3 min-w-0">
                            {act.status === "completed" ? (
                              <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
                            ) : (
                              <Clock className="h-4 w-4 text-amber-500 shrink-0" />
                            )}
                            <div className="min-w-0">
                              <p className="truncate font-medium">{act.title}</p>
                              <p className="text-xs text-muted-foreground">{act.project_name}</p>
                            </div>
                          </div>
                          <span className="text-xs text-muted-foreground shrink-0">
                            {formatRelativeDate(act.updated_at)}
                          </span>
                        </div>
                      ))
                    )}
                  </Card>
                </div>
              </div>

              {/* Right Column: Revision & Connected Repos */}
              <div className="space-y-6">
                <div className="space-y-3">
                  <h2 className="text-base font-semibold flex items-center gap-2">
                    <RefreshCw className="h-4 w-4 text-amber-500" />
                    Concepts Needing Revision
                  </h2>
                  <Card className="divide-y divide-border">
                    {data.concepts_needing_revision.length === 0 ? (
                      <p className="p-4 text-xs text-muted-foreground">
                        All caught up! Take lesson quizzes to build your spaced-repetition memory schedule.
                      </p>
                    ) : (
                      data.concepts_needing_revision.map((c: any) => (
                        <div key={c.concept_id} className="p-3.5 space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <p className="text-sm font-medium">{c.concept_name}</p>
                            <Badge variant="warning">{Math.round(c.confidence * 100)}%</Badge>
                          </div>
                          <div className="flex items-center justify-between text-xs text-muted-foreground">
                            <span>{c.project_name}</span>
                            <Link
                              href={`/projects/${c.project_id}?tab=learn`}
                              className="inline-flex items-center gap-1 text-primary hover:underline"
                            >
                              Review <ArrowRight className="h-3 w-3" />
                            </Link>
                          </div>
                        </div>
                      ))
                    )}
                  </Card>
                </div>

                <div className="space-y-3">
                  <h2 className="text-base font-semibold flex items-center gap-2">
                    <FolderGit2 className="h-4 w-4 text-primary" />
                    Recently Connected Repos
                  </h2>
                  <Card className="divide-y divide-border">
                    {data.recently_connected_repositories.map((r: any) => (
                      <div
                        key={r.id}
                        className="flex items-center justify-between px-4 py-2.5 text-xs hover:bg-secondary/40 cursor-pointer"
                        onClick={() => router.push(`/projects/${r.project_id}`)}
                      >
                        <div className="min-w-0">
                          <p className="truncate font-medium text-foreground">{r.name}</p>
                          <p className="flex items-center gap-1.5 text-muted-foreground mt-0.5">
                            <GitBranch className="h-3 w-3" />
                            {r.current_branch || "main"} · {r.file_count} files
                          </p>
                        </div>
                        {r.primary_language && <Badge variant="secondary">{r.primary_language}</Badge>}
                      </div>
                    ))}
                  </Card>
                </div>
              </div>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
