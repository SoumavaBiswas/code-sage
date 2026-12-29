"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles, Check } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/AuthProvider";
import { Button, Card } from "@/components/ui/primitives";

const LANGUAGES = ["Python", "TypeScript", "JavaScript", "Java", "Go", "C++", "C#", "Rust", "PHP"];
const FRAMEWORKS = ["FastAPI", "Django", "React", "Next.js", "Express.js", "Spring Boot", "PostgreSQL", "Redis", "Kafka", "Docker"];

export default function OnboardingPage() {
  const router = useRouter();
  const { refreshUser } = useAuth();
  const [experienceLevel, setExperienceLevel] = useState<"beginner" | "intermediate" | "advanced">("beginner");
  const [years, setYears] = useState(0);
  const [knownLanguages, setKnownLanguages] = useState<string[]>([]);
  const [familiarFrameworks, setFamiliarFrameworks] = useState<string[]>([]);
  const [dbExp, setDbExp] = useState<"none" | "basic" | "intermediate" | "advanced">("none");
  const [distExp, setDistExp] = useState<"none" | "basic" | "intermediate" | "advanced">("none");
  const [saving, setSaving] = useState(false);

  const toggleItem = (list: string[], setList: (v: string[]) => void, item: string) => {
    setList(list.includes(item) ? list.filter((i) => i !== item) : [...list, item]);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.updateOnboarding({
        experience_level: experienceLevel,
        years_experience: years,
        known_languages: knownLanguages,
        familiar_frameworks: familiarFrameworks,
        database_experience: dbExp,
        distributed_systems_experience: distExp,
        default_difficulty: experienceLevel,
        onboarding_completed: true,
      });
      await refreshUser();
      router.push("/projects/new");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl px-6 py-12 space-y-6">
      <div className="space-y-2 text-center">
        <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-primary/15 text-primary">
          <Sparkles className="h-5 w-5" />
        </div>
        <h1 className="text-2xl font-bold tracking-tight">Personalize Your AI Tutor</h1>
        <p className="text-sm text-muted-foreground">
          Tell CodeSage your background so it starts at the right pace. Beginner-friendly teaching is the default,
          and you can switch difficulty anytime.
        </p>
      </div>

      <Card className="p-6 space-y-6">
        <div className="space-y-2">
          <label className="text-sm font-semibold">1. Teaching Mode & Experience Level</label>
          <div className="grid gap-3 sm:grid-cols-3">
            {(
              [
                ["beginner", "Beginner (Default)", "Simple English, analogies first, zero assumed jargon"],
                ["intermediate", "Intermediate", "Clear architectural flows + practical trade-offs"],
                ["advanced", "Advanced", "Deep internals, concurrency, failure modes"],
              ] as const
            ).map(([val, title, desc]) => (
              <button
                key={val}
                type="button"
                onClick={() => setExperienceLevel(val)}
                className={`rounded-xl border p-3.5 text-left transition-all ${
                  experienceLevel === val
                    ? "border-primary bg-primary/10 ring-1 ring-primary"
                    : "border-border hover:bg-secondary/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-semibold">{title}</span>
                  {experienceLevel === val && <Check className="h-4 w-4 text-primary" />}
                </div>
                <p className="mt-1 text-xs text-muted-foreground">{desc}</p>
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-semibold">2. Programming Languages You Know</label>
          <div className="flex flex-wrap gap-2">
            {LANGUAGES.map((lang) => {
              const active = knownLanguages.includes(lang);
              return (
                <button
                  key={lang}
                  type="button"
                  onClick={() => toggleItem(knownLanguages, setKnownLanguages, lang)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-secondary/40 text-foreground hover:bg-secondary"
                  }`}
                >
                  {lang}
                </button>
              );
            })}
          </div>
        </div>

        <div className="space-y-2">
          <label className="text-sm font-semibold">3. Familiar Frameworks & Infrastructure</label>
          <div className="flex flex-wrap gap-2">
            {FRAMEWORKS.map((fw) => {
              const active = familiarFrameworks.includes(fw);
              return (
                <button
                  key={fw}
                  type="button"
                  onClick={() => toggleItem(familiarFrameworks, setFamiliarFrameworks, fw)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-secondary/40 text-foreground hover:bg-secondary"
                  }`}
                >
                  {fw}
                </button>
              );
            })}
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <label className="text-xs font-semibold">Database Experience</label>
            <select
              value={dbExp}
              onChange={(e) => setDbExp(e.target.value as any)}
              className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
            >
              <option value="none">None / Just Starting</option>
              <option value="basic">Basic SQL / CRUD</option>
              <option value="intermediate">Schema design & ORMs</option>
              <option value="advanced">Indexing, tuning & scaling</option>
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs font-semibold">Distributed Systems Experience</label>
            <select
              value={distExp}
              onChange={(e) => setDistExp(e.target.value as any)}
              className="h-9 w-full rounded-lg border border-input bg-background px-3 text-sm"
            >
              <option value="none">None / New to microservices</option>
              <option value="basic">Familiar with APIs & queues</option>
              <option value="intermediate">Built services with Redis/Kafka</option>
              <option value="advanced">Production distributed systems</option>
            </select>
          </div>
        </div>

        <div className="flex items-center justify-between pt-2">
          <Button variant="ghost" onClick={() => router.push("/")}>
            Skip for now
          </Button>
          <Button onClick={handleSave} loading={saving}>
            Save Profile & Connect First Codebase
          </Button>
        </div>
      </Card>
    </div>
  );
}
