"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Github, Sparkles, BookOpen, ShieldCheck, Layers } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Button, Card, Input } from "@/components/ui/primitives";

export default function AuthPage() {
  const router = useRouter();
  const { setSession } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("register");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "register"
          ? await api.register({ email, username, password, full_name: fullName || undefined })
          : await api.login({ email, password });
      setSession(res.access_token, res.user);
      if (mode === "register" && !res.user.experience_profile?.onboarding_completed) {
        router.push("/onboarding");
      } else {
        router.push("/");
      }
    } catch (err: any) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  };

  const handleGithubOAuth = async () => {
    setError(null);
    try {
      const { authorize_url } = await api.githubLoginUrl();
      window.location.href = authorize_url;
    } catch (err: any) {
      setError(err.message || "GitHub OAuth is not configured on this server.");
    }
  };

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      {/* Left hero */}
      <div className="hidden lg:flex flex-col justify-between border-r border-border bg-gradient-to-br from-primary/15 via-background to-background p-12">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <Sparkles className="h-5 w-5" />
          </div>
          <span className="text-xl font-bold tracking-tight">CodeSage</span>
        </div>

        <div className="max-w-lg space-y-6">
          <h1 className="text-4xl font-bold tracking-tight leading-tight">
            Onboard into real software systems, not language syntax tutorials.
          </h1>
          <p className="text-base text-muted-foreground leading-relaxed">
            Connect any GitHub repository, organization, or local multi-repo workspace. CodeSage conducts
            senior-engineer knowledge transfer—mapping business domains, entity lifecycles, end-to-end
            execution flows, failure scenarios, and change impact directly from verified source code.
          </p>
          <div className="grid gap-3 pt-2">
            <div className="flex items-start gap-3 rounded-xl border border-border bg-card/60 p-3.5">
              <BookOpen className="mt-0.5 h-5 w-5 text-primary shrink-0" />
              <div>
                <p className="text-sm font-semibold">Beginner-First Pedagogy</p>
                <p className="text-xs text-muted-foreground">
                  Everyday analogies, line-by-line walkthroughs, and prerequisite-aware lessons.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-xl border border-border bg-card/60 p-3.5">
              <Layers className="mt-0.5 h-5 w-5 text-primary shrink-0" />
              <div>
                <p className="text-sm font-semibold">Real AST + Vector + Graph Intelligence</p>
                <p className="text-xs text-muted-foreground">
                  Grounded in Tree-sitter symbols, call graphs, and verified file/line citations.
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-xl border border-border bg-card/60 p-3.5">
              <ShieldCheck className="mt-0.5 h-5 w-5 text-primary shrink-0" />
              <div>
                <p className="text-sm font-semibold">Read-Only & Secret-Safe</p>
                <p className="text-xs text-muted-foreground">
                  Never modifies or executes your source code. Secrets are automatically redacted.
                </p>
              </div>
            </div>
          </div>
        </div>

        <p className="text-xs text-muted-foreground">
          Built for learners onboarding to real production systems and AI-generated branches.
        </p>
      </div>

      {/* Right form */}
      <div className="flex items-center justify-center p-6 sm:p-12">
        <Card className="w-full max-w-md p-6 sm:p-8 space-y-6">
          <div className="space-y-1.5">
            <h2 className="text-2xl font-bold tracking-tight">
              {mode === "register" ? "Create your CodeSage account" : "Welcome back"}
            </h2>
            <p className="text-sm text-muted-foreground">
              {mode === "register"
                ? "Your learning progress, quizzes, and glossary are saved independently per project."
                : "Sign in to resume right where you left off."}
            </p>
          </div>

          <div className="grid grid-cols-2 rounded-lg bg-secondary p-1">
            <button
              type="button"
              onClick={() => {
                setMode("register");
                setError(null);
              }}
              className={`rounded-md py-1.5 text-xs font-semibold transition-colors ${
                mode === "register" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"
              }`}
            >
              Sign Up
            </button>
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={`rounded-md py-1.5 text-xs font-semibold transition-colors ${
                mode === "login" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"
              }`}
            >
              Sign In
            </button>
          </div>

          {error && (
            <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="text-xs font-medium">Email</label>
              <Input
                type="email"
                required
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            {mode === "register" && (
              <>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Username</label>
                  <Input
                    required
                    placeholder="dev_learner"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Full Name (optional)</label>
                  <Input
                    placeholder="Alex Rivera"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </div>
              </>
            )}

            <div className="space-y-1.5">
              <label className="text-xs font-medium">Password</label>
              <Input
                type="password"
                required
                minLength={8}
                placeholder="Minimum 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            <Button type="submit" className="w-full" size="lg" loading={loading}>
              {mode === "register" ? "Create Account & Continue" : "Sign In"}
            </Button>
          </form>

          <div className="relative">
            <div className="absolute inset-0 flex items-center">
              <span className="w-full border-t border-border" />
            </div>
            <div className="relative flex justify-center text-xs uppercase">
              <span className="bg-card px-2 text-muted-foreground">or continue with</span>
            </div>
          </div>

          <Button type="button" variant="outline" className="w-full" onClick={handleGithubOAuth}>
            <Github className="h-4 w-4" />
            Continue with GitHub OAuth
          </Button>
        </Card>
      </div>
    </div>
  );
}
