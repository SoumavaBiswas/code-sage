"use client";

import React, { useState } from "react";
import { ArrowRight, Code2, FolderTree, Search, Sparkles } from "lucide-react";
import { Badge, Button, Card, Input } from "@/components/ui/primitives";
import { ArchitectureInfographic } from "@/components/system/ArchitectureInfographic";

export function ArchitectureExplorerView({
  systemModel,
  onOpenFile,
  onAskTutor,
}: {
  systemModel: any;
  onOpenFile: (filePath: string) => void;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const components: any[] = systemModel?.components || [];
  const [selectedId, setSelectedId] = useState<string>(components[0]?.id || "");
  const [query, setQuery] = useState("");
  const [showComponentExplorer, setShowComponentExplorer] = useState(false);

  const filtered = components.filter((c) => {
    if (!query.trim()) return true;
    const q = query.toLowerCase();
    const blob = `${c.name} ${c.layer} ${c.what_it_does} ${c.repository_mapping?.directory} ${(c.repository_mapping?.key_files || []).join(" ")} ${(c.data_handled || []).join(" ")}`.toLowerCase();
    return blob.includes(q);
  });

  const active = filtered.find((c) => c.id === selectedId) || filtered[0] || null;

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Executive Solution-Architecture Flow Board + Simple Step-by-Step Guide */}
      <ArchitectureInfographic
        systemModel={systemModel}
        onOpenFile={onOpenFile}
        onAskTutor={onAskTutor}
        onSelectComponentId={(id) => {
          setSelectedId(id);
          setShowComponentExplorer(true);
        }}
        variant="full"
      />

      {/* Progressive Disclosure: Component -> Repository Explorer hidden until user asks for more */}
      {components.length > 0 && (
        <div className="space-y-4">
          <div className="flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3">
            <div className="text-xs text-muted-foreground">
              <span className="font-semibold text-foreground">Component &amp; Repository Code Explorer</span>{" "}
              — Browse all {components.length} modules, directories, symbols, and file links.
            </div>
            <Button
              size="xs"
              variant="outline"
              onClick={() => setShowComponentExplorer((v) => !v)}
            >
              {showComponentExplorer ? "Hide Component Explorer" : `Explore All ${components.length} Components`}
            </Button>
          </div>

          {showComponentExplorer && (
            <div className="grid gap-5 lg:grid-cols-12">
        <div className="lg:col-span-5 space-y-3">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="pl-9"
              placeholder="Where is auth, API, workers, payments…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>

          <div className="space-y-2 max-h-[62vh] overflow-y-auto pr-1">
            {filtered.map((comp) => {
              const isSelected = active?.id === comp.id;
              return (
                <button
                  key={comp.id}
                  type="button"
                  onClick={() => setSelectedId(comp.id)}
                  className={`w-full rounded-xl border p-3.5 text-left transition-all ${
                    isSelected
                      ? "border-primary bg-primary/8 ring-1 ring-primary"
                      : "border-border bg-card hover:bg-secondary/40"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-sm">{comp.name}</span>
                    <Badge variant="outline" className="text-[10px]">
                      {comp.layer}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground line-clamp-2">{comp.what_it_does}</p>
                  <p className="mt-2 font-mono text-[11px] text-primary/90 truncate">
                    {comp.repository_mapping?.repository} / {comp.repository_mapping?.directory}
                  </p>
                </button>
              );
            })}
          </div>
        </div>

        {/* Selected Component Detail */}
        <div className="lg:col-span-7">
          {active ? (
            <Card className="p-6 space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <Badge variant="secondary">{active.layer}</Badge>
                  <h3 className="mt-1.5 text-lg font-bold tracking-tight">{active.name}</h3>
                  <p className="mt-1 text-sm text-foreground/90">{active.what_it_does}</p>
                </div>
                <Button
                  size="sm"
                  onClick={() =>
                    onAskTutor(
                      `Walk me through the "${active.name}" component in ${active.repository_mapping?.directory}: why it exists, how it communicates with neighboring components, and where to make changes safely.`,
                      "where_to_change"
                    )
                  }
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Explain with KT Tutor
                </Button>
              </div>

              <div className="grid gap-3 sm:grid-cols-2 text-xs">
                <div className="rounded-lg bg-secondary/50 p-3.5 space-y-1">
                  <p className="font-semibold text-foreground">Why It Exists</p>
                  <p className="text-muted-foreground leading-relaxed">{active.why_it_exists}</p>
                </div>
                <div className="rounded-lg bg-secondary/50 p-3.5 space-y-1">
                  <p className="font-semibold text-foreground">Owned Responsibility</p>
                  <p className="text-muted-foreground leading-relaxed">{active.responsibility}</p>
                </div>
              </div>

              {(active.communicates_with?.length > 0 || active.data_handled?.length > 0) && (
                <div className="grid gap-3 sm:grid-cols-2 text-xs">
                  <div className="space-y-1.5">
                    <p className="font-semibold text-muted-foreground">Communicates With</p>
                    <div className="flex flex-wrap gap-1.5">
                      {(active.communicates_with || []).length > 0 ? (
                        active.communicates_with.map((t: string) => (
                          <Badge key={t} variant="outline" className="font-mono text-[11px]">
                            {t}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">Self-contained boundary</span>
                      )}
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <p className="font-semibold text-muted-foreground">Data Entities Handled</p>
                    <div className="flex flex-wrap gap-1.5">
                      {(active.data_handled || []).length > 0 ? (
                        active.data_handled.map((d: string) => (
                          <Badge key={d} variant="default" className="text-[11px]">
                            {d}
                          </Badge>
                        ))
                      ) : (
                        <span className="text-muted-foreground">No direct DB writes observed</span>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Repository -> Directory -> File -> Symbol Mapping */}
              <div className="border-t border-border pt-4 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <FolderTree className="h-4 w-4 text-primary" />
                  <span>
                    Repository Implementation: <code>{active.repository_mapping?.repository}</code> →{" "}
                    <code>{active.repository_mapping?.directory}</code>
                  </span>
                </div>

                <div className="space-y-1.5">
                  <p className="text-[11px] font-medium text-muted-foreground">Key Files (click to inspect source)</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(active.repository_mapping?.key_files || []).map((fp: string) => (
                      <button
                        key={fp}
                        type="button"
                        onClick={() => onOpenFile(fp)}
                        className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2.5 py-1 font-mono text-xs text-primary hover:border-primary"
                      >
                        <Code2 className="h-3 w-3" />
                        {fp}
                      </button>
                    ))}
                  </div>
                </div>

                {active.repository_mapping?.key_symbols?.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="text-[11px] font-medium text-muted-foreground">Key Symbols</p>
                    <div className="divide-y divide-border rounded-lg border border-border text-xs">
                      {active.repository_mapping.key_symbols.slice(0, 8).map((sym: any, idx: number) => (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => onOpenFile(sym.file_path)}
                          className="flex w-full items-center justify-between px-3 py-2 text-left hover:bg-secondary/50"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="font-mono font-medium truncate">{sym.name}</span>
                            <Badge variant="outline" className="text-[10px]">
                              {sym.type}
                            </Badge>
                          </div>
                          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-muted-foreground shrink-0">
                            L{sym.start_line} <ArrowRight className="h-3 w-3" />
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </Card>
          ) : (
            <Card className="p-8 text-center text-xs text-muted-foreground">
              Select an architecture component to explore its repository mapping.
            </Card>
          )}
        </div>
      </div>
          )}
        </div>
      )}
    </div>
  );
}
