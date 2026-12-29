"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Building2,
  Check,
  ChevronRight,
  Folder,
  FolderGit2,
  FolderOpen,
  GitBranch,
  Github,
  HardDrive,
  Search,
  ShieldAlert,
  Sparkles,
  ArrowUp,
} from "lucide-react";
import { api, localAgentApi } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, Spinner } from "@/components/ui/primitives";

type SourceTab = "github_repo" | "github_org" | "local_workspace";

export default function NewProjectPage() {
  const router = useRouter();
  const { user, loading: authLoading } = useAuth();
  const [tab, setTab] = useState<SourceTab>("github_repo");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  // Option A: GitHub Repo
  const [repoUrl, setRepoUrl] = useState("");
  const [repoMeta, setRepoMeta] = useState<any | null>(null);
  const [selectedBranch, setSelectedBranch] = useState("");
  const [inspectingRepo, setInspectingRepo] = useState(false);

  // Option B: GitHub Org
  const [orgInput, setOrgInput] = useState("");
  const [orgMeta, setOrgMeta] = useState<any | null>(null);
  const [selectedOrgRepos, setSelectedOrgRepos] = useState<string[]>([]);
  const [inspectingOrg, setInspectingOrg] = useState(false);

  // Option C: Local Workspace
  const [agentOnline, setAgentOnline] = useState(false);
  const [agentNativePicker, setAgentNativePicker] = useState(false);
  const [localPath, setLocalPath] = useState("");
  const [browserData, setBrowserData] = useState<any | null>(null);
  const [browsing, setBrowsing] = useState(false);
  const [scanData, setScanData] = useState<any | null>(null);
  const [scanning, setScanning] = useState(false);
  const [excludedLocalRepos, setExcludedLocalRepos] = useState<string[]>([]);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    localAgentApi.health().then((h) => {
      if (h) {
        setAgentOnline(true);
        setAgentNativePicker(Boolean(h.native_picker_available));
      }
    });
  }, [user, authLoading, router]);

  // Browse local directory via Local Agent (preferred) or local backend
  const browseFolder = async (targetPath?: string) => {
    setBrowsing(true);
    setError(null);
    try {
      const res = agentOnline
        ? await localAgentApi.browse(targetPath)
        : await api.browseLocalDir(targetPath);
      setBrowserData(res);
      if (!localPath && res?.current_path) {
        setLocalPath(res.current_path);
      }
    } catch (err: any) {
      setError(err.message || "Unable to browse local directory.");
    } finally {
      setBrowsing(false);
    }
  };

  useEffect(() => {
    if (tab === "local_workspace" && !browserData && user) {
      browseFolder();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, user]);

  const handleNativeFolderPick = async () => {
    setError(null);
    try {
      if (agentOnline) {
        const res = await localAgentApi.pickFolder(localPath || undefined);
        if (!res.cancelled && res.path) {
          setLocalPath(res.path);
          await handleScanLocal(res.path);
          await browseFolder(res.path);
        }
      } else {
        setError(
          "Local Workspace Agent is not running on port 8401. Use the interactive folder browser below or start `local-agent/agent.py` for native OS dialogs."
        );
      }
    } catch (err: any) {
      setError(err.message || "Failed to open native folder picker.");
    }
  };

  const handleScanLocal = async (pathOverride?: string) => {
    const target = (pathOverride ?? localPath).trim();
    if (!target) return;
    setScanning(true);
    setError(null);
    try {
      const res = agentOnline ? await localAgentApi.scan(target) : await api.scanLocalWorkspace(target);
      setScanData(res);
      setExcludedLocalRepos([]);
      if (!name && res.workspace_name) setName(res.workspace_name);
    } catch (err: any) {
      setError(err.message || "Failed to scan local workspace.");
      setScanData(null);
    } finally {
      setScanning(false);
    }
  };

  const handleInspectGithubRepo = async () => {
    if (!repoUrl.trim()) return;
    setInspectingRepo(true);
    setError(null);
    try {
      const meta = await api.discoverGithubRepo(repoUrl.trim());
      setRepoMeta(meta);
      setSelectedBranch(meta.default_branch);
      if (!name) setName(meta.name);
      if (!description && meta.description) setDescription(meta.description);
    } catch (err: any) {
      setError(err.message);
      setRepoMeta(null);
    } finally {
      setInspectingRepo(false);
    }
  };

  const handleInspectGithubOrg = async () => {
    if (!orgInput.trim()) return;
    setInspectingOrg(true);
    setError(null);
    try {
      const meta = await api.discoverGithubOrg(orgInput.trim());
      setOrgMeta(meta);
      setSelectedOrgRepos(meta.repositories.slice(0, 5).map((r: any) => r.name));
      if (!name) setName(`${meta.name} Architecture`);
      if (!description && meta.description) setDescription(meta.description);
    } catch (err: any) {
      setError(err.message);
      setOrgMeta(null);
    } finally {
      setInspectingOrg(false);
    }
  };

  const handleCreate = async () => {
    setError(null);
    const projectName = name.trim();
    if (!projectName) {
      setError("Please enter a project name.");
      return;
    }

    setCreating(true);
    try {
      const payload: Record<string, any> = {
        name: projectName,
        description: description.trim() || null,
        source_type: tab,
        auto_index: true,
      };
      if (tab === "github_repo") {
        if (!repoUrl.trim()) throw new Error("Enter a GitHub repository URL.");
        payload.source_url = repoUrl.trim();
        payload.branch = selectedBranch || undefined;
      } else if (tab === "github_org") {
        if (!orgInput.trim()) throw new Error("Enter a GitHub organization URL or name.");
        payload.source_url = orgInput.trim();
        payload.selected_repos = selectedOrgRepos;
      } else {
        if (!localPath.trim()) throw new Error("Select a local workspace folder.");
        payload.local_path = localPath.trim();
        payload.excluded_repos = excludedLocalRepos;
      }

      const created = await api.createProject(payload);
      router.push(`/projects/${created.id}`);
    } catch (err: any) {
      setError(err.message || "Failed to create project.");
    } finally {
      setCreating(false);
    }
  };

  if (authLoading || !user) return <Spinner label="Loading..." />;

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6 p-6 lg:p-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Connect a Codebase</h1>
          <p className="text-sm text-muted-foreground">
            Choose how to connect your code. CodeSage analyzes source files read-only and automatically generates
            a progressive learning curriculum.
          </p>
        </div>

        {/* 3 Method Tabs */}
        <div className="grid gap-3 sm:grid-cols-3">
          {(
            [
              ["github_repo", "GitHub Repository", "Connect a single public or private repo", Github],
              ["github_org", "GitHub Organization", "Discover & map multiple org repositories", Building2],
              ["local_workspace", "Local Workspace", "Scan a local folder with multiple Git repos", HardDrive],
            ] as const
          ).map(([key, title, desc, Icon]) => (
            <button
              key={key}
              type="button"
              onClick={() => {
                setTab(key);
                setError(null);
              }}
              className={`flex flex-col items-start rounded-xl border p-4 text-left transition-all ${
                tab === key
                  ? "border-primary bg-primary/10 ring-1 ring-primary"
                  : "border-border bg-card hover:bg-secondary/40"
              }`}
            >
              <Icon className={`h-5 w-5 ${tab === key ? "text-primary" : "text-muted-foreground"}`} />
              <span className="mt-2.5 text-sm font-semibold">{title}</span>
              <span className="mt-0.5 text-xs text-muted-foreground">{desc}</span>
            </button>
          ))}
        </div>

        {error && (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-3 text-xs text-destructive">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <Card className="p-6 space-y-6">
          {/* Option A: GitHub Repository */}
          {tab === "github_repo" && (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold">GitHub Repository URL</label>
                <div className="flex gap-2">
                  <Input
                    placeholder="https://github.com/fastapi/fastapi"
                    value={repoUrl}
                    onChange={(e) => setRepoUrl(e.target.value)}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    loading={inspectingRepo}
                    onClick={handleInspectGithubRepo}
                  >
                    <Search className="h-4 w-4" />
                    Inspect
                  </Button>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Public repositories work immediately. For private repositories, connect GitHub OAuth or add a
                  read-only token in Settings.
                </p>
              </div>

              {repoMeta && (
                <div className="rounded-lg border border-border bg-secondary/40 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="text-sm font-semibold">{repoMeta.full_name}</p>
                      <p className="text-xs text-muted-foreground">{repoMeta.description}</p>
                    </div>
                    <div className="flex items-center gap-1.5">
                      {repoMeta.primary_language && <Badge>{repoMeta.primary_language}</Badge>}
                      {repoMeta.is_private && <Badge variant="warning">Private</Badge>}
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium flex items-center gap-1.5">
                      <GitBranch className="h-3.5 w-3.5" /> Branch to index
                    </label>
                    <select
                      value={selectedBranch}
                      onChange={(e) => setSelectedBranch(e.target.value)}
                      className="h-9 w-full max-w-xs rounded-lg border border-input bg-background px-3 text-sm"
                    >
                      {(repoMeta.branches || [repoMeta.default_branch]).map((b: string) => (
                        <option key={b} value={b}>
                          {b} {b === repoMeta.default_branch ? "(default)" : ""}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Option B: GitHub Organization */}
          {tab === "github_org" && (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <label className="text-xs font-semibold">GitHub Organization URL or Name</label>
                <div className="flex gap-2">
                  <Input
                    placeholder="https://github.com/pydantic or pallets"
                    value={orgInput}
                    onChange={(e) => setOrgInput(e.target.value)}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    loading={inspectingOrg}
                    onClick={handleInspectGithubOrg}
                  >
                    <Search className="h-4 w-4" />
                    Discover Repos
                  </Button>
                </div>
              </div>

              {orgMeta && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <p className="text-xs font-semibold">
                      Found {orgMeta.total_repos} repositories in {orgMeta.name} — select repositories to unify:
                    </p>
                    <div className="flex gap-2">
                      <Button
                        type="button"
                        variant="ghost"
                        size="xs"
                        onClick={() =>
                          setSelectedOrgRepos(orgMeta.repositories.slice(0, 15).map((r: any) => r.name))
                        }
                      >
                        Select Top 15
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="xs"
                        onClick={() => setSelectedOrgRepos([])}
                      >
                        Clear
                      </Button>
                    </div>
                  </div>
                  <div className="max-h-64 overflow-y-auto rounded-lg border border-border divide-y divide-border">
                    {orgMeta.repositories.map((r: any) => {
                      const checked = selectedOrgRepos.includes(r.name);
                      return (
                        <label
                          key={r.full_name}
                          className="flex cursor-pointer items-center justify-between px-3.5 py-2.5 text-xs hover:bg-secondary/40"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() =>
                                setSelectedOrgRepos((prev) =>
                                  checked ? prev.filter((x) => x !== r.name) : [...prev, r.name]
                                )
                              }
                              className="h-4 w-4 rounded border-input accent-primary"
                            />
                            <div className="min-w-0">
                              <p className="truncate font-medium">{r.name}</p>
                              <p className="truncate text-muted-foreground">{r.description}</p>
                            </div>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {r.primary_language && <Badge variant="secondary">{r.primary_language}</Badge>}
                            {r.is_private && <Badge variant="warning">Private</Badge>}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Option C: Local Workspace */}
          {tab === "local_workspace" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-secondary/40 px-3.5 py-2.5 text-xs">
                <div className="flex items-center gap-2">
                  <span
                    className={`h-2 w-2 rounded-full ${
                      agentOnline ? "bg-emerald-500" : "bg-amber-500"
                    }`}
                  />
                  <span>
                    {agentOnline
                      ? "CodeSage Local Workspace Agent connected (127.0.0.1:8401)"
                      : "Using local backend filesystem bridge (start local-agent/agent.py for OS native dialog)"}
                  </span>
                </div>
                {agentOnline && (
                  <Button type="button" size="xs" variant="outline" onClick={handleNativeFolderPick}>
                    <FolderOpen className="h-3.5 w-3.5" />
                    {agentNativePicker ? "Open Native Folder Picker" : "Pick Folder"}
                  </Button>
                )}
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-semibold">Workspace Folder Path</label>
                <div className="flex gap-2">
                  <Input
                    placeholder="/home/user/company-workspace"
                    value={localPath}
                    onChange={(e) => setLocalPath(e.target.value)}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    loading={scanning}
                    onClick={() => handleScanLocal()}
                  >
                    <Search className="h-4 w-4" />
                    Scan Repos
                  </Button>
                </div>
              </div>

              {/* Interactive Local Directory Browser */}
              {browserData && (
                <div className="rounded-lg border border-border overflow-hidden">
                  <div className="flex items-center justify-between bg-secondary/50 px-3 py-2 text-xs">
                    <div className="flex items-center gap-2 min-w-0">
                      <Folder className="h-3.5 w-3.5 text-primary shrink-0" />
                      <span className="truncate font-mono">{browserData.current_path}</span>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {browserData.parent_path && (
                        <Button
                          type="button"
                          size="xs"
                          variant="ghost"
                          onClick={() => {
                            setLocalPath(browserData.parent_path);
                            browseFolder(browserData.parent_path);
                          }}
                        >
                          <ArrowUp className="h-3 w-3" /> Up
                        </Button>
                      )}
                      <Button
                        type="button"
                        size="xs"
                        variant="outline"
                        onClick={() => {
                          setLocalPath(browserData.current_path);
                          handleScanLocal(browserData.current_path);
                        }}
                      >
                        Select This Folder
                      </Button>
                    </div>
                  </div>
                  {browsing ? (
                    <Spinner label="Reading directory..." />
                  ) : (
                    <div className="max-h-48 overflow-y-auto divide-y divide-border">
                      {browserData.directories.map((dir: any) => (
                        <div
                          key={dir.path}
                          onClick={() => {
                            setLocalPath(dir.path);
                            browseFolder(dir.path);
                          }}
                          className="flex cursor-pointer items-center justify-between px-3 py-2 text-xs hover:bg-secondary/50"
                        >
                          <div className="flex items-center gap-2 min-w-0">
                            {dir.is_git_repo ? (
                              <FolderGit2 className="h-3.5 w-3.5 text-emerald-500 shrink-0" />
                            ) : (
                              <Folder className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                            )}
                            <span className="truncate">{dir.name}</span>
                          </div>
                          <div className="flex items-center gap-1.5 shrink-0">
                            {dir.is_git_repo && <Badge variant="success">Git repo</Badge>}
                            {dir.contains_git_repos && <Badge variant="default">Multi-repo workspace</Badge>}
                            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* Discovered Repositories Preview */}
              {scanData && (
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold">
                      Discovered {scanData.total_repositories} repository(ies) in{" "}
                      <code className="text-primary">{scanData.root_path}</code>
                    </span>
                    <span className="text-muted-foreground">Uncheck any repository to exclude it</span>
                  </div>
                  <div className="max-h-64 overflow-y-auto rounded-lg border border-border divide-y divide-border">
                    {scanData.repositories.map((repo: any) => {
                      const excluded = excludedLocalRepos.includes(repo.name);
                      return (
                        <label
                          key={repo.local_path}
                          className="flex cursor-pointer items-center justify-between px-3.5 py-2.5 text-xs hover:bg-secondary/40"
                        >
                          <div className="flex items-center gap-2.5 min-w-0">
                            <input
                              type="checkbox"
                              checked={!excluded}
                              onChange={() =>
                                setExcludedLocalRepos((prev) =>
                                  excluded ? prev.filter((x) => x !== repo.name) : [...prev, repo.name]
                                )
                              }
                              className="h-4 w-4 rounded accent-primary"
                            />
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5">
                                <span className="font-semibold">{repo.name}</span>
                                {repo.is_submodule && <Badge variant="warning">submodule</Badge>}
                              </div>
                              <p className="text-muted-foreground">
                                {repo.relative_path} · branch `{repo.current_branch}`
                                {repo.commit_sha ? ` (${repo.commit_sha.slice(0, 7)})` : ""} · {repo.file_count} files
                              </p>
                            </div>
                          </div>
                          <div className="flex flex-wrap gap-1 justify-end">
                            {repo.primary_language && <Badge variant="secondary">{repo.primary_language}</Badge>}
                            {(repo.frameworks || []).slice(0, 2).map((fw: string) => (
                              <Badge key={fw} variant="outline">
                                {fw}
                              </Badge>
                            ))}
                          </div>
                        </label>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Project Metadata */}
          <div className="grid gap-4 border-t border-border pt-5 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold">Project Name</label>
              <Input
                placeholder="e.g., Payment Platform or FastAPI Core"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-semibold">Short Description (optional)</label>
              <Input
                placeholder="What are you trying to learn in this codebase?"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>
          </div>

          <div className="flex items-center justify-between pt-2">
            <p className="text-xs text-muted-foreground">
              Read-only analysis · respects <code>.gitignore</code> · redacts secrets automatically.
            </p>
            <Button onClick={handleCreate} loading={creating} size="lg">
              <Sparkles className="h-4 w-4" />
              Create & Generate Course
            </Button>
          </div>
        </Card>
      </div>
    </AppShell>
  );
}
