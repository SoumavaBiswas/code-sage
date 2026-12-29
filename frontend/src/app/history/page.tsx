"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { CheckCircle2, Clock, History, MessageSquare, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Spinner } from "@/components/ui/primitives";
import { formatRelativeDate } from "@/lib/utils";

export default function LearningHistoryPage() {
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
        .history()
        .then(setData)
        .finally(() => setLoading(false));
    }
  }, [user, authLoading, router]);

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6 p-6 lg:p-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Learning History</h1>
          <p className="text-sm text-muted-foreground">
            Your persistent record of completed lessons, quiz attempts, and AI tutor conversations.
          </p>
        </div>

        {loading ? (
          <Spinner label="Loading history..." />
        ) : !data ||
          (data.lessons.length === 0 && data.quizzes.length === 0 && data.conversations.length === 0) ? (
          <EmptyState
            icon={<History className="h-6 w-6" />}
            title="No learning history yet"
            description="Complete lessons, take quizzes, or chat with the AI tutor to build your persistent learning record."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-3">
              <h2 className="text-sm font-semibold">Lessons ({data.lessons.length})</h2>
              <Card className="divide-y divide-border">
                {data.lessons.map((l: any, idx: number) => (
                  <div
                    key={idx}
                    onClick={() => router.push(`/projects/${l.project_id}?tab=learn&lesson=${l.lesson_id}`)}
                    className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs hover:bg-secondary/40"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      {l.status === "completed" ? (
                        <CheckCircle2 className="h-4 w-4 text-emerald-500 shrink-0" />
                      ) : (
                        <Clock className="h-4 w-4 text-amber-500 shrink-0" />
                      )}
                      <div className="min-w-0">
                        <p className="truncate font-medium text-foreground">{l.lesson_title}</p>
                        <p className="text-muted-foreground">
                          {l.project_name} · {l.difficulty_mode}
                        </p>
                      </div>
                    </div>
                    <span className="text-muted-foreground shrink-0">{formatRelativeDate(l.updated_at)}</span>
                  </div>
                ))}
              </Card>
            </div>

            <div className="space-y-6">
              <div className="space-y-3">
                <h2 className="text-sm font-semibold">Quiz Attempts ({data.quizzes.length})</h2>
                <Card className="divide-y divide-border">
                  {data.quizzes.length === 0 ? (
                    <p className="p-4 text-xs text-muted-foreground">No quiz attempts yet.</p>
                  ) : (
                    data.quizzes.map((q: any) => (
                      <div key={q.attempt_id} className="p-3.5 space-y-1 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="inline-flex items-center gap-1.5 font-medium">
                            {q.is_correct ? (
                              <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                            ) : (
                              <XCircle className="h-3.5 w-3.5 text-amber-500" />
                            )}
                            {q.project_name}
                          </span>
                          <Badge variant={q.is_correct ? "success" : "warning"}>
                            {Math.round(q.score * 100)}%
                          </Badge>
                        </div>
                        <p className="text-muted-foreground line-clamp-2">{q.feedback}</p>
                      </div>
                    ))
                  )}
                </Card>
              </div>

              <div className="space-y-3">
                <h2 className="text-sm font-semibold">Tutor Conversations ({data.conversations.length})</h2>
                <Card className="divide-y divide-border">
                  {data.conversations.length === 0 ? (
                    <p className="p-4 text-xs text-muted-foreground">No tutor conversations yet.</p>
                  ) : (
                    data.conversations.map((c: any) => (
                      <div
                        key={c.id}
                        onClick={() => router.push(`/projects/${c.project_id}?tab=tutor`)}
                        className="flex cursor-pointer items-center justify-between px-4 py-3 text-xs hover:bg-secondary/40"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <MessageSquare className="h-3.5 w-3.5 text-primary shrink-0" />
                          <div className="min-w-0">
                            <p className="truncate font-medium">{c.title}</p>
                            <p className="text-muted-foreground">{c.project_name}</p>
                          </div>
                        </div>
                        <span className="text-muted-foreground shrink-0">{formatRelativeDate(c.updated_at)}</span>
                      </div>
                    ))
                  )}
                </Card>
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
