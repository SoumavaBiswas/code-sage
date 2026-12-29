"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Github,
  HardDrive,
  KeyRound,
  ShieldCheck,
  Zap,
} from "lucide-react";
import { api, localAgentApi } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Card, Input, Spinner } from "@/components/ui/primitives";

const PROVIDER_PRESETS: Record<
  string,
  { label: string; defaultModel: string; placeholderKey: string; models: string[] }
> = {
  groq: {
    label: "Groq (Ultra-Fast LPU Inference)",
    defaultModel: "groq/openai/gpt-oss-120b",
    placeholderKey: "gsk_...",
    models: [
      "groq/openai/gpt-oss-120b",
      "groq/openai/gpt-oss-20b",
      "groq/llama-3.3-70b-versatile",
      "groq/llama-3.1-8b-instant",
      "groq/meta-llama/llama-4-scout-17b-16e-instruct",
    ],
  },
  openai: {
    label: "OpenAI",
    defaultModel: "gpt-4o-mini",
    placeholderKey: "sk-...",
    models: ["gpt-4o-mini", "gpt-4o", "o3-mini"],
  },
  anthropic: {
    label: "Anthropic Claude",
    defaultModel: "claude-3-5-sonnet-20241022",
    placeholderKey: "sk-ant-...",
    models: ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022"],
  },
  gemini: {
    label: "Google Gemini",
    defaultModel: "gemini/gemini-2.0-flash",
    placeholderKey: "AIza...",
    models: ["gemini/gemini-2.0-flash", "gemini/gemini-2.5-pro"],
  },
  openrouter: {
    label: "OpenRouter",
    defaultModel: "openrouter/openai/gpt-4o-mini",
    placeholderKey: "sk-or-...",
    models: ["openrouter/openai/gpt-4o-mini", "openrouter/anthropic/claude-3.5-sonnet"],
  },
  ollama: {
    label: "Ollama (Local)",
    defaultModel: "ollama/llama3.1",
    placeholderKey: "ollama (no key needed if OLLAMA_API_BASE set)",
    models: ["ollama/llama3.1", "ollama/qwen2.5-coder"],
  },
};

export default function SettingsPage() {
  const router = useRouter();
  const { user, loading: authLoading, refreshUser } = useAuth();
  const [fullName, setFullName] = useState("");
  const [difficulty, setDifficulty] = useState<"beginner" | "intermediate" | "advanced">("beginner");
  const [llmProvider, setLlmProvider] = useState("groq");
  const [llmModel, setLlmModel] = useState("groq/openai/gpt-oss-120b");
  const [llmApiKey, setLlmApiKey] = useState("");
  const [githubToken, setGithubToken] = useState("");
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [testingLlm, setTestingLlm] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [privacy, setPrivacy] = useState<any | null>(null);
  const [metrics, setMetrics] = useState<any | null>(null);
  const [agentStatus, setAgentStatus] = useState<any | null>(null);

  useEffect(() => {
    if (!authLoading && !user) {
      router.replace("/auth");
      return;
    }
    if (user) {
      setFullName(user.full_name || "");
      setDifficulty(user.default_difficulty);
      const prov =
        user.llm_provider ||
        (user.preferred_llm_model?.startsWith("groq/")
          ? "groq"
          : user.preferred_llm_model?.startsWith("gemini/")
          ? "gemini"
          : user.preferred_llm_model?.includes("claude")
          ? "anthropic"
          : user.preferred_llm_model?.startsWith("openrouter/")
          ? "openrouter"
          : user.preferred_llm_model?.startsWith("ollama/")
          ? "ollama"
          : "groq");
      setLlmProvider(prov);
      setLlmModel(user.preferred_llm_model || PROVIDER_PRESETS[prov]?.defaultModel || "groq/openai/gpt-oss-120b");
      api.privacyStatus().then(setPrivacy).catch(() => {});
      api.observabilityMetrics().then(setMetrics).catch(() => {});
      localAgentApi.health().then(setAgentStatus);
    }
  }, [user, authLoading, router]);

  const handleProviderChange = (nextProv: string) => {
    setLlmProvider(nextProv);
    const preset = PROVIDER_PRESETS[nextProv];
    if (preset) {
      setLlmModel(preset.defaultModel);
    }
    setTestResult(null);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setSavedMsg(null);
    setTestResult(null);
    try {
      const payload: Record<string, any> = {
        full_name: fullName,
        default_difficulty: difficulty,
        llm_provider: llmProvider,
        preferred_llm_model: llmModel,
      };
      if (llmApiKey.trim()) payload.llm_api_key = llmApiKey.trim();
      if (githubToken.trim()) payload.github_token = githubToken.trim();
      await api.updateSettings(payload);
      await refreshUser();
      setLlmApiKey("");
      setGithubToken("");
      setSavedMsg("Settings saved securely (credentials encrypted at rest).");
      api.privacyStatus().then(setPrivacy).catch(() => {});
    } finally {
      setSaving(false);
    }
  };

  const handleTestLlm = async () => {
    setTestingLlm(true);
    setTestResult(null);
    try {
      const res = await api.testLlmConnection();
      setTestResult({
        ok: true,
        text: `Connected to ${res.model} in ${res.latency_ms}ms (reply: "${res.reply}")`,
      });
      api.observabilityMetrics().then(setMetrics).catch(() => {});
    } catch (err: any) {
      setTestResult({ ok: false, text: err.message || "LLM connection test failed." });
    } finally {
      setTestingLlm(false);
    }
  };

  if (authLoading || !user) return <Spinner label="Loading..." />;

  const activePreset = PROVIDER_PRESETS[llmProvider] || PROVIDER_PRESETS.groq;

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl space-y-6 p-6 lg:p-8">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
          <p className="text-sm text-muted-foreground">
            Manage teaching depth, encrypted Groq / OpenAI / Anthropic / Gemini LiteLLM credentials, and GitHub access.
          </p>
        </div>

        <form onSubmit={handleSave} className="space-y-6">
          <Card className="p-6 space-y-4">
            <h2 className="text-base font-semibold">Learner Profile & Onboarding Depth</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Display Name</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Default Knowledge-Transfer Depth</label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value as any)}
                  className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
                >
                  <option value="beginner">Beginner (New to this codebase — analogies & full context)</option>
                  <option value="intermediate">Intermediate (Service boundaries, flows & edge cases)</option>
                  <option value="advanced">Advanced (Operations, concurrency, trade-offs & blast radius)</option>
                </select>
              </div>
            </div>
            <div>
              <Button type="button" size="xs" variant="outline" onClick={() => router.push("/onboarding")}>
                Update Experience Assessment Questionnaire
              </Button>
            </div>
          </Card>

          <Card className="p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-primary" />
                LLM Provider Configuration (LiteLLM — Groq, OpenAI, Anthropic, Gemini)
              </h2>
              <Badge variant={privacy?.external_llm_enabled ? "success" : "secondary"}>
                {privacy?.external_llm_enabled
                  ? `Active: ${privacy.active_model}`
                  : "Local AST Synthesizer (No API Key)"}
              </Badge>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Provider</label>
                <select
                  value={llmProvider}
                  onChange={(e) => handleProviderChange(e.target.value)}
                  className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
                >
                  {Object.entries(PROVIDER_PRESETS).map(([key, cfg]) => (
                    <option key={key} value={key}>
                      {cfg.label}
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium">LiteLLM Model Name</label>
                <Input
                  list="codesage-model-presets"
                  placeholder={activePreset.defaultModel}
                  value={llmModel}
                  onChange={(e) => setLlmModel(e.target.value)}
                />
                <datalist id="codesage-model-presets">
                  {activePreset.models.map((m) => (
                    <option key={m} value={m} />
                  ))}
                </datalist>
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {activePreset.models.map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setLlmModel(m)}
                  className={`rounded-full border px-2.5 py-0.5 font-mono text-[11px] transition-colors ${
                    llmModel === m
                      ? "border-primary bg-primary/15 text-primary"
                      : "border-border bg-secondary/50 text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            <div className="space-y-1.5">
              <label className="text-xs font-medium">
                {activePreset.label} API Key (encrypted at rest with Fernet)
              </label>
              <Input
                type="password"
                placeholder={user.has_llm_api_key ? "•••••••• (leave blank to keep saved key)" : activePreset.placeholderKey}
                value={llmApiKey}
                onChange={(e) => setLlmApiKey(e.target.value)}
              />
              {llmProvider === "groq" && (
                <p className="text-[11px] text-muted-foreground">
                  Get a free or paid Groq API key (<code>gsk_...</code>) from console.groq.com. You can also set{" "}
                  <code>GROQ_API_KEY</code> in <code>.env</code>.
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 pt-1">
              <Button type="button" size="sm" variant="outline" loading={testingLlm} onClick={handleTestLlm}>
                <Zap className="h-3.5 w-3.5" />
                Test LLM Connection
              </Button>
              <span className="text-[11px] text-muted-foreground">
                Save settings first if you just entered a new key or changed models.
              </span>
            </div>

            {testResult && (
              <div
                className={`flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs ${
                  testResult.ok
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                    : "border-destructive/40 bg-destructive/10 text-destructive"
                }`}
              >
                {testResult.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <AlertCircle className="h-4 w-4 shrink-0" />}
                <span>{testResult.text}</span>
              </div>
            )}
          </Card>

          <Card className="p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold flex items-center gap-2">
                <Github className="h-4 w-4" />
                GitHub Private Repository Access
              </h2>
              <Badge variant={user.has_github_token ? "success" : "outline"}>
                {user.has_github_token
                  ? `Connected${user.github_username ? ` (@${user.github_username})` : ""}`
                  : "Public Repos Only"}
              </Badge>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium">
                Read-Only GitHub Personal Access Token (never exposed to browser)
              </label>
              <Input
                type="password"
                placeholder={user.has_github_token ? "•••••••• (leave blank to keep)" : "ghp_... or github_pat_..."}
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
              />
            </div>
          </Card>

          {savedMsg && (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-600 dark:text-emerald-400">
              <CheckCircle2 className="h-4 w-4" />
              {savedMsg}
            </div>
          )}

          <div className="flex justify-end">
            <Button type="submit" loading={saving}>
              Save Settings
            </Button>
          </div>
        </form>

        {/* System Status: Local Agent, Privacy, Observability */}
        <div className="grid gap-4 md:grid-cols-2">
          <Card className="p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-primary" />
              Local Workspace Agent
            </h3>
            <p className="text-muted-foreground">
              Status:{" "}
              <strong className={agentStatus ? "text-emerald-500" : "text-amber-500"}>
                {agentStatus ? `Online (${agentStatus.platform})` : "Offline (fallback bridge active)"}
              </strong>
            </p>
            <p className="text-muted-foreground">
              Run <code>python local-agent/agent.py</code> for native OS folder dialogs on port 8401.
            </p>
          </Card>

          <Card className="p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary" />
              LLM Observability
            </h3>
            {metrics ? (
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div>Calls: <strong>{metrics.total_llm_calls}</strong></div>
                <div>Tokens: <strong>{metrics.total_tokens}</strong></div>
                <div>Avg Latency: <strong>{metrics.avg_latency_ms}ms</strong></div>
                <div>Est. Cost: <strong>${metrics.total_cost_usd}</strong></div>
              </div>
            ) : (
              <p className="text-muted-foreground">No external LLM calls recorded yet.</p>
            )}
          </Card>
        </div>

        {privacy && (
          <Card className="p-5 space-y-2 text-xs">
            <h3 className="text-sm font-semibold flex items-center gap-2 text-emerald-600 dark:text-emerald-400">
              <ShieldCheck className="h-4 w-4" />
              Privacy & Source Code Processing Notice
            </h3>
            <p className="text-muted-foreground leading-relaxed">{privacy.source_code_handling}</p>
            <p className="text-muted-foreground">
              Active Engine: <code>{privacy.active_model}</code>
            </p>
          </Card>
        )}
      </div>
    </AppShell>
  );
}
