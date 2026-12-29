"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, Search } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Card, EmptyState, Input, Spinner } from "@/components/ui/primitives";

export default function GlobalGlossaryPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [entries, setEntries] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);

  const load = (query?: string) => {
    setLoading(true);
    api
      .globalGlossary(query)
      .then(setEntries)
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) load();
  }, [user, authLoading, router]);

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-5xl space-y-6 p-6 lg:p-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Glossary</h1>
            <p className="text-sm text-muted-foreground">
              Every technical term explained in plain English across all your CodeSage projects.
            </p>
          </div>
          <div className="relative w-full sm:w-72">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder="Search glossary terms…"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                load(e.target.value);
              }}
            />
          </div>
        </div>

        {loading ? (
          <Spinner label="Loading glossary..." />
        ) : entries.length === 0 ? (
          <EmptyState
            icon={<BookOpen className="h-6 w-6" />}
            title="No glossary entries yet"
            description="Glossary terms are automatically extracted and explained when you index a project."
          />
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {entries.map((e) => (
              <Card key={e.id} className="p-5 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-semibold text-base">{e.term}</h3>
                  <Badge variant="secondary">{e.project_name}</Badge>
                </div>
                <p className="text-sm text-foreground/90">{e.beginner_definition}</p>
                <p className="text-xs text-muted-foreground">{e.technical_definition}</p>
                <div className="rounded-lg bg-secondary/50 p-2.5 text-xs">
                  <strong>Analogy / Example:</strong> {e.practical_example}
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
