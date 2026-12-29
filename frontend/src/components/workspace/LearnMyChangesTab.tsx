"use client";

import React, { useEffect, useState } from "react";
import { GitCompare, Sparkles, AlertCircle, FilePlus, FileEdit, FileMinus } from "lucide-react";
import { api } from "@/lib/api";
import { Badge, Button, Card, Input, Spinner } from "@/components/ui/primitives";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { CodeBlock } from "@/components/CodeBlock";

export function LearnMyChangesTab({ projectId }: { projectId: string }) {
  const [refsData, setRefsData] = useState<any[]>([]);
  const [selectedRepoId, setSelectedRepoId] = useState<string>("");
  const [baseRef, setBaseRef] = useState("HEAD~1");
  const [headRef, setHeadRef] = useState("HEAD");
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<any | null>(null);
  const [history, setHistory] = useState<any[]>([]);

  useEffect(() => {
    api.branchRefs(projectId).then((res) => {
      const repos = res.repositories || [];
      setRefsData(repos);
      if (repos.length > 0) {
        setSelectedRepoId(repos[0].repository_id);
        const refs: string[] = repos[0].refs || [];
        if (refs.length >= 2) {
          setBaseRef(refs[1]);
          setHeadRef(refs[0]);
        }
      }
    });
    api.listComparisons(projectId).then((list) => {
      setHistory(list);
      if (list.length > 0) setResult(list[0]);
    });
  }, [projectId]);

  const activeRepo = refsData.find((r) => r.repository_id === selectedRepoId);

  const handleCompare = async () => {
    setError(null);
    setComparing(true);
    try {
      const comp = await api.compareBranches(projectId, {
        repository_id: selectedRepoId || null,
        base_ref: baseRef.trim(),
        head_ref: headRef.trim(),
      });
      setResult(comp);
      setHistory((prev) => [comp, ...prev]);
    } catch (err: any) {
      setError(err.message || "Unable to compare those branches or commits.");
    } finally {
      setComparing(false);
    }
  };

  return (
    <div className="space-y-6">
      <Card className="p-5 space-y-4">
        <div className="space-y-1">
          <h2 className="text-base font-semibold flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-primary" />
            Learn My Changes (AI-Generated Code & Branch Diff Tutor)
          </h2>
          <p className="text-xs text-muted-foreground">
            Compare any base branch, feature branch, or commit range (e.g. <code>main</code> vs{" "}
            <code>feature/auth</code> or <code>HEAD~1</code> vs <code>HEAD</code>). CodeSage generates an
            8-part mini-course strictly grounded in the real git diff without inventing intent.
          </p>
        </div>

        <div className="grid gap-3 sm:grid-cols-4">
          {refsData.length > 1 && (
            <div className="space-y-1">
              <label className="text-xs font-medium">Repository</label>
              <select
                value={selectedRepoId}
                onChange={(e) => setSelectedRepoId(e.target.value)}
                className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
              >
                {refsData.map((r) => (
                  <option key={r.repository_id} value={r.repository_id}>
                    {r.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div className="space-y-1">
            <label className="text-xs font-medium">Base Branch / Commit</label>
            <Input
              list="codesage-refs"
              value={baseRef}
              onChange={(e) => setBaseRef(e.target.value)}
              placeholder="main or HEAD~1"
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium">Feature Branch / Head</label>
            <Input
              list="codesage-refs"
              value={headRef}
              onChange={(e) => setHeadRef(e.target.value)}
              placeholder="feature-branch or HEAD"
            />
          </div>
          <div className="flex items-end">
            <Button className="w-full" loading={comparing} onClick={handleCompare}>
              <Sparkles className="h-4 w-4" />
              Generate Change Mini-Course
            </Button>
          </div>
        </div>

        <datalist id="codesage-refs">
          {(activeRepo?.refs || []).map((r: string) => (
            <option key={r} value={r} />
          ))}
        </datalist>

        {error && (
          <div className="flex items-center gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
      </Card>

      {comparing && <Spinner label="Analyzing git diff, changed symbols & dependencies..." />}

      {result && !comparing && (
        <div className="space-y-5">
          {/* Diff summary counts */}
          <div className="grid gap-3 sm:grid-cols-3">
            <Card className="p-4 flex items-center gap-3">
              <FilePlus className="h-5 w-5 text-emerald-500" />
              <div>
                <p className="text-xs text-muted-foreground">New Files</p>
                <p className="text-lg font-bold">{result.diff_summary?.added_files?.length || 0}</p>
              </div>
            </Card>
            <Card className="p-4 flex items-center gap-3">
              <FileEdit className="h-5 w-5 text-amber-500" />
              <div>
                <p className="text-xs text-muted-foreground">Modified Files</p>
                <p className="text-lg font-bold">{result.diff_summary?.modified_files?.length || 0}</p>
              </div>
            </Card>
            <Card className="p-4 flex items-center gap-3">
              <FileMinus className="h-5 w-5 text-red-500" />
              <div>
                <p className="text-xs text-muted-foreground">Deleted Files</p>
                <p className="text-lg font-bold">{result.diff_summary?.deleted_files?.length || 0}</p>
              </div>
            </Card>
          </div>

          {/* 8-Part Change Mini-Course */}
          <div className="grid gap-4 lg:grid-cols-2">
            {(
              [
                ["1. What Changed?", result.mini_course?.what_changed],
                ["2. What Problem Does It Address?", result.mini_course?.problem_addressed],
                ["3. New Components Introduced", result.mini_course?.new_components],
                ["4. How Does the Implementation Work?", result.mini_course?.how_it_works],
                ["5. How Do Components Interact?", result.mini_course?.component_interactions],
                ["6. Impact on Existing Code", result.mini_course?.impact_on_existing_code],
              ] as const
            ).map(([heading, body]) => (
              <Card key={heading} className="p-5 space-y-2">
                <h3 className="text-sm font-semibold text-primary">{heading}</h3>
                <MarkdownRenderer content={body || "No observed changes in this category."} />
              </Card>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-5 space-y-2">
              <h3 className="text-sm font-semibold text-primary">
                7. What to Understand Before Modifying This Code
              </h3>
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted-foreground">
                {(result.mini_course?.before_you_modify || []).map((item: string, idx: number) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </Card>
            <Card className="p-5 space-y-2">
              <h3 className="text-sm font-semibold text-primary">8. Edge Cases to Know</h3>
              <ul className="list-disc space-y-1.5 pl-5 text-sm text-muted-foreground">
                {(result.mini_course?.edge_cases || []).map((item: string, idx: number) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </Card>
          </div>

          {result.diff_summary?.patch_preview && (
            <Card className="p-4 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold">Observed Git Diff ({result.base_ref}..{result.head_ref})</h3>
                <Badge variant="outline">{result.changed_symbols?.length || 0} changed symbols</Badge>
              </div>
              <div className="max-h-96 overflow-y-auto">
                <CodeBlock code={result.diff_summary.patch_preview} language="diff" filePath={`${result.base_ref}..${result.head_ref}`} />
              </div>
            </Card>
          )}
        </div>
      )}

      {history.length > 1 && (
        <Card className="p-4 space-y-2">
          <h3 className="text-xs font-semibold text-muted-foreground">Previous Comparisons</h3>
          <div className="flex flex-wrap gap-2">
            {history.map((h) => (
              <Button key={h.id} size="xs" variant="outline" onClick={() => setResult(h)}>
                {h.base_ref} → {h.head_ref}
              </Button>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
