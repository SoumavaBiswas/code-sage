"use client";

import React, { useEffect, useState } from "react";
import { FileCode2, GitFork, Search, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, Input, Spinner } from "@/components/ui/primitives";
import { CodeBlock } from "@/components/CodeBlock";

const ENTITY_TYPES = ["", "endpoint", "model", "class", "function", "method", "worker", "entrypoint", "test"];

export function CodeExplorerTab({
  projectId,
  initialFilePath,
  onAskTutor,
}: {
  projectId: string;
  initialFilePath?: string | null;
  onAskTutor: (prompt: string) => void;
}) {
  const [entityType, setEntityType] = useState("");
  const [search, setSearch] = useState("");
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedFile, setSelectedFile] = useState<string | null>(initialFilePath || null);
  const [fileContent, setFileContent] = useState<any | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);

  const loadEntities = async () => {
    setLoading(true);
    try {
      const res = await api.explorerEntities(projectId, {
        entity_type: entityType || undefined,
        q: search.trim() || undefined,
      });
      setData(res);
      if (!selectedFile && res.files?.length > 0) {
        setSelectedFile(res.files[0]);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadEntities();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, entityType]);

  useEffect(() => {
    if (initialFilePath) setSelectedFile(initialFilePath);
  }, [initialFilePath]);

  useEffect(() => {
    if (!selectedFile) return;
    setLoadingFile(true);
    api
      .explorerFile(projectId, selectedFile)
      .then(setFileContent)
      .catch(() => setFileContent(null))
      .finally(() => setLoadingFile(false));
  }, [projectId, selectedFile]);

  return (
    <div className="grid gap-4 lg:grid-cols-12">
      {/* Left: File & Symbol browser */}
      <Card className="lg:col-span-4 p-4 space-y-3 max-h-[75vh] flex flex-col">
        <div className="flex gap-2">
          <Input
            placeholder="Filter files or symbols…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadEntities()}
          />
          <Button size="sm" variant="secondary" onClick={loadEntities}>
            <Search className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="flex flex-wrap gap-1">
          {ENTITY_TYPES.map((t) => (
            <button
              key={t || "all"}
              type="button"
              onClick={() => setEntityType(t)}
              className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium border transition-colors ${
                entityType === t
                  ? "border-primary bg-primary/15 text-primary"
                  : "border-border text-muted-foreground hover:bg-secondary"
              }`}
            >
              {t || "all"}
            </button>
          ))}
        </div>

        {loading ? (
          <Spinner label="Loading symbols..." />
        ) : (
          <div className="flex-1 overflow-y-auto divide-y divide-border">
            {(data?.entities || []).map((ent: any) => (
              <button
                key={ent.id}
                type="button"
                onClick={() => setSelectedFile(ent.file_path)}
                className={`flex w-full items-start justify-between gap-2 px-2 py-2 text-left text-xs hover:bg-secondary/50 ${
                  selectedFile === ent.file_path ? "bg-primary/10" : ""
                }`}
              >
                <div className="min-w-0">
                  <p className="truncate font-mono font-medium text-foreground">{ent.name}</p>
                  <p className="truncate text-[11px] text-muted-foreground">
                    {ent.file_path}:{ent.start_line}
                  </p>
                </div>
                <Badge variant="outline" className="text-[10px] shrink-0">
                  {ent.entity_type}
                </Badge>
              </button>
            ))}
          </div>
        )}
      </Card>

      {/* Right: Source viewer + relationships */}
      <div className="lg:col-span-8 space-y-4">
        {loadingFile ? (
          <Spinner label="Reading source file..." />
        ) : fileContent ? (
          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <FileCode2 className="h-4 w-4 text-primary shrink-0" />
                <span className="truncate font-mono text-xs font-semibold">{fileContent.file_path}</span>
                <Badge variant="secondary">{fileContent.language}</Badge>
                <span className="text-xs text-muted-foreground">{fileContent.line_count} lines</span>
              </div>
              <Button
                size="xs"
                onClick={() =>
                  onAskTutor(
                    `Please teach me what \`${fileContent.file_path}\` does in simple terms with an analogy and explain its main symbols.`
                  )
                }
              >
                <Sparkles className="h-3.5 w-3.5" />
                Teach Me This File
              </Button>
            </div>
            <div className="max-h-[52vh] overflow-y-auto">
              <CodeBlock
                code={fileContent.content}
                language={fileContent.language}
                filePath={fileContent.file_path}
                startLine={1}
                endLine={fileContent.line_count}
              />
            </div>
          </Card>
        ) : (
          <Card className="p-8 text-center text-xs text-muted-foreground">
            Select a file or symbol on the left to inspect its source code.
          </Card>
        )}

        {/* Observed vs Inferred Relationships */}
        {data?.relationships && data.relationships.length > 0 && (
          <Card className="p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold flex items-center gap-1.5">
                <GitFork className="h-3.5 w-3.5 text-primary" />
                Code Relationships (Observed vs Inferred)
              </h3>
              <span className="text-[11px] text-muted-foreground">{data.relationships.length} edges</span>
            </div>
            <div className="max-h-48 overflow-y-auto divide-y divide-border text-xs">
              {data.relationships.slice(0, 30).map((r: any) => (
                <div key={r.id} className="flex items-center justify-between py-2 gap-2">
                  <div className="truncate font-mono">
                    <span className="text-foreground">{r.source_name}</span>{" "}
                    <span className="text-primary">→ {r.relationship_type} →</span>{" "}
                    <span className="text-foreground">{r.target_name}</span>
                  </div>
                  <Badge variant={r.is_inferred ? "warning" : "success"} className="text-[10px] shrink-0">
                    {r.is_inferred ? "Inferred" : "Observed"}
                  </Badge>
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
