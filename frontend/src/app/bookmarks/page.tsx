"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Bookmark, Trash2, ArrowRight } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, EmptyState, Spinner } from "@/components/ui/primitives";
import { formatRelativeDate } from "@/lib/utils";

export default function BookmarksPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) {
      api
        .bookmarks()
        .then(setItems)
        .finally(() => setLoading(false));
    }
  }, [user, authLoading, router]);

  const handleDelete = async (id: string) => {
    await api.deleteBookmark(id);
    setItems((prev) => prev.filter((x) => x.id !== id));
  };

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6 p-6 lg:p-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Bookmarks</h1>
          <p className="text-sm text-muted-foreground">
            Saved lessons, glossary terms, and source files for quick revision.
          </p>
        </div>

        {loading ? (
          <Spinner label="Loading bookmarks..." />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<Bookmark className="h-6 w-6" />}
            title="No bookmarks yet"
            description="Bookmark lessons or glossary definitions while studying to build your personal quick-reference list."
          />
        ) : (
          <Card className="divide-y divide-border">
            {items.map((b) => (
              <div key={b.id} className="flex items-center justify-between gap-3 p-4">
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">{b.item_type}</Badge>
                    <p className="truncate font-semibold text-sm">{b.title}</p>
                  </div>
                  {b.notes && <p className="text-xs text-muted-foreground line-clamp-2">{b.notes}</p>}
                  <p className="text-[11px] text-muted-foreground">Saved {formatRelativeDate(b.created_at)}</p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    size="xs"
                    variant="outline"
                    onClick={() =>
                      router.push(
                        b.item_type === "lesson"
                          ? `/projects/${b.project_id}?tab=learn&lesson=${b.item_id}`
                          : `/projects/${b.project_id}?tab=glossary`
                      )
                    }
                  >
                    Open <ArrowRight className="h-3 w-3" />
                  </Button>
                  <Button size="xs" variant="ghost" onClick={() => handleDelete(b.id)}>
                    <Trash2 className="h-3.5 w-3.5 text-muted-foreground hover:text-destructive" />
                  </Button>
                </div>
              </div>
            ))}
          </Card>
        )}
      </div>
    </AppShell>
  );
}
