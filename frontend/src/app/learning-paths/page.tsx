"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { GraduationCap, ArrowRight } from "lucide-react";
import { api, Project } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, EmptyState, ProgressBar, Spinner } from "@/components/ui/primitives";

export default function LearningPathsPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) {
      api
        .listProjects()
        .then(setProjects)
        .finally(() => setLoading(false));
    }
  }, [user, authLoading, router]);

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6 p-6 lg:p-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Learning Paths</h1>
          <p className="text-sm text-muted-foreground">
            Each connected codebase automatically generates a 6-level senior-engineer onboarding curriculum:
            Product Context → System Architecture → Core Workflows → Deep Implementation → Operations → Change Impact.
          </p>
        </div>

        {loading ? (
          <Spinner label="Loading learning paths..." />
        ) : projects.length === 0 ? (
          <EmptyState
            icon={<GraduationCap className="h-6 w-6" />}
            title="No learning paths yet"
            description="Connect a repository or local workspace to generate your first structured curriculum."
            action={<Button onClick={() => router.push("/projects/new")}>Connect Codebase</Button>}
          />
        ) : (
          <div className="space-y-4">
            {projects.map((p) => {
              const pct = p.lesson_count ? Math.round((p.completed_lesson_count / p.lesson_count) * 100) : 0;
              return (
                <Card key={p.id} className="p-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="space-y-2 flex-1">
                    <div className="flex items-center gap-2">
                      <h2 className="text-base font-semibold">Mastering {p.name}</h2>
                      <Badge variant={p.status === "ready" ? "success" : "warning"}>{p.status}</Badge>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {p.architecture_summary?.purpose || p.description || "Structured 4-level curriculum"}
                    </p>
                    <div className="max-w-md space-y-1">
                      <div className="flex justify-between text-xs text-muted-foreground">
                        <span>
                          {p.completed_lesson_count}/{p.lesson_count} lessons completed
                        </span>
                        <span>{pct}%</span>
                      </div>
                      <ProgressBar value={pct} />
                    </div>
                  </div>
                  <Button
                    disabled={p.status !== "ready"}
                    onClick={() => router.push(`/projects/${p.id}?tab=learn`)}
                  >
                    Open Curriculum <ArrowRight className="h-4 w-4" />
                  </Button>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </AppShell>
  );
}
