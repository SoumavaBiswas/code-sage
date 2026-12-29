"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bookmark,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  Clock,
  Code2,
  ExternalLink,
  HelpCircle,
  LayoutList,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  RefreshCw,
  Sparkles,
  XCircle,
} from "lucide-react";
import {
  api,
  CheckpointEvalResult,
  Course,
  GlossaryEntry,
  KTStep,
  KTStepCodeRef,
  LessonDetail,
} from "@/lib/api";
import { Badge, Button, Card, ProgressBar, Spinner, Textarea } from "@/components/ui/primitives";
import { CodeBlock } from "@/components/CodeBlock";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { MermaidDiagram } from "@/components/MermaidDiagram";
import { TutorPanel } from "@/components/workspace/TutorPanel";
import { QuizPanel } from "@/components/workspace/QuizPanel";
import { cn, difficultyBadgeVariant, levelLabel } from "@/lib/utils";

const STEP_CONVERSATIONAL_CONTROLS: Array<{
  action: string;
  label: string;
  promptFor: (step: KTStep) => string;
}> = [
  {
    action: "explain_simpler",
    label: "Explain this more simply",
    promptFor: (s) => `Explain "${s.title}" even more simply using a familiar everyday scenario.`,
  },
  {
    action: "show_diagram",
    label: "Show me a diagram",
    promptFor: (s) => `Show me a visual Mermaid diagram explaining "${s.title}".`,
  },
  {
    action: "line_by_line",
    label: "Walk me through the code",
    promptFor: (s) => `Walk me through the actual code responsibilities behind "${s.title}".`,
  },
  {
    action: "why_chosen",
    label: "Why does this component exist?",
    promptFor: (s) => `Why does the component in "${s.title}" exist separately instead of being combined elsewhere?`,
  },
  {
    action: "another_example",
    label: "Give me a real example",
    promptFor: (s) => `Walk me through another real business example of "${s.title}" in this codebase.`,
  },
  {
    action: "what_if_fails",
    label: "What happens if this fails?",
    promptFor: (s) => `What happens in production if "${s.title}" fails or a dependency times out?`,
  },
  {
    action: "connect_previous",
    label: "Connect to previous step",
    promptFor: (s) => `How does "${s.title}" connect directly to the previous component we discussed?`,
  },
];

function ExpandableCodeRef({
  codeRef,
  onOpenFile,
}: {
  codeRef: KTStepCodeRef;
  onOpenFile: (fp: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-lg border border-border bg-secondary/30 overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-2 text-xs">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-2 min-w-0 text-left hover:text-primary transition-colors"
        >
          {expanded ? (
            <ChevronDown className="h-3.5 w-3.5 shrink-0 text-primary" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
          )}
          <Code2 className="h-3.5 w-3.5 shrink-0 text-primary" />
          <span className="truncate font-mono font-medium">{codeRef.label}</span>
        </button>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="text-[11px] font-medium text-primary hover:underline"
          >
            {expanded ? "Hide code" : "Inspect code"}
          </button>
          <button
            type="button"
            onClick={() => onOpenFile(codeRef.file_path)}
            className="text-muted-foreground hover:text-foreground"
            title="Open full file in Code Explorer"
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {codeRef.why_it_matters && !expanded && (
        <p className="px-9 pb-2 text-[11px] text-muted-foreground">{codeRef.why_it_matters}</p>
      )}

      {expanded && codeRef.snippet && (
        <div className="border-t border-border p-3 space-y-2 bg-background/60">
          {codeRef.why_it_matters && (
            <p className="text-xs text-muted-foreground">{codeRef.why_it_matters}</p>
          )}
          <CodeBlock
            code={codeRef.snippet}
            language={codeRef.language || "python"}
            filePath={codeRef.file_path}
            startLine={codeRef.start_line}
            endLine={codeRef.end_line}
            symbolName={codeRef.symbol}
          />
        </div>
      )}
    </div>
  );
}

export function LearnWorkspace({
  projectId,
  course,
  glossary,
  initialLessonId,
  defaultDifficulty,
  onCourseUpdated,
  onOpenFile,
}: {
  projectId: string;
  course: Course;
  glossary: GlossaryEntry[];
  initialLessonId?: string | null;
  defaultDifficulty: "beginner" | "intermediate" | "advanced";
  onCourseUpdated: () => void;
  onOpenFile: (filePath: string) => void;
}) {
  const [selectedLessonId, setSelectedLessonId] = useState<string>(
    initialLessonId || course.lessons[0]?.id || ""
  );
  const [lesson, setLesson] = useState<LessonDetail | null>(null);
  const [loadingLesson, setLoadingLesson] = useState(false);
  const [difficulty, setDifficulty] = useState<"beginner" | "intermediate" | "advanced">(
    defaultDifficulty
  );
  const [completing, setCompleting] = useState(false);
  const [leftOpen, setLeftOpen] = useState(true);
  const [rightOpen, setRightOpen] = useState(true);
  const [rightTab, setRightTab] = useState<"tutor" | "glossary">("tutor");
  const [bookmarked, setBookmarked] = useState(false);

  // Interactive KT Step Progression State
  const [viewMode, setViewMode] = useState<"guided" | "outline">("guided");
  const [unlockedIndex, setUnlockedIndex] = useState(0);
  const [activeStepIndex, setActiveStepIndex] = useState(0);
  const [cpAnswers, setCpAnswers] = useState<Record<number, string>>({});
  const [cpResults, setCpResults] = useState<Record<number, CheckpointEvalResult>>({});
  const [cpSubmitting, setCpSubmitting] = useState<number | null>(null);
  const [cpBypassed, setCpBypassed] = useState<Record<number, boolean>>({});
  const [showQuiz, setShowQuiz] = useState(false);

  // Step-aware tutor prompt trigger
  const [tutorTrigger, setTutorTrigger] = useState<{ prompt: string; action: string } | null>(null);
  const stepEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (initialLessonId) setSelectedLessonId(initialLessonId);
  }, [initialLessonId]);

  useEffect(() => {
    if (!selectedLessonId) return;
    setLoadingLesson(true);
    setCpAnswers({});
    setCpResults({});
    setCpBypassed({});
    setShowQuiz(false);
    api
      .getLesson(selectedLessonId)
      .then((detail) => {
        setLesson(detail);
        setBookmarked(false);
        const total = detail.content_json?.kt_steps?.length || 1;
        const savedIdx = Math.min(total - 1, Math.max(0, detail.last_section_index || 0));
        setUnlockedIndex(savedIdx);
        setActiveStepIndex(savedIdx);
      })
      .finally(() => setLoadingLesson(false));
  }, [selectedLessonId]);

  const steps: KTStep[] = lesson?.content_json?.kt_steps || [];
  const totalSteps = steps.length;

  const advanceToStep = async (nextIdx: number) => {
    if (!lesson || totalSteps === 0) return;
    const clamped = Math.min(totalSteps - 1, Math.max(0, nextIdx));
    setUnlockedIndex((prev) => Math.max(prev, clamped));
    setActiveStepIndex(clamped);
    api.saveLessonStepProgress(lesson.id, Math.max(unlockedIndex, clamped), 20).catch(() => {});
    setTimeout(() => {
      stepEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }, 100);
  };

  const handleSubmitCheckpoint = async (stepIndex: number) => {
    if (!lesson) return;
    const ans = (cpAnswers[stepIndex] || "").trim();
    if (!ans) return;
    setCpSubmitting(stepIndex);
    try {
      const res = await api.submitLessonCheckpoint(lesson.id, stepIndex, ans);
      setCpResults((prev) => ({ ...prev, [stepIndex]: res }));
      if (res.is_correct && stepIndex + 1 < totalSteps) {
        setUnlockedIndex((prev) => Math.max(prev, stepIndex + 1));
      }
      onCourseUpdated();
    } finally {
      setCpSubmitting(null);
    }
  };

  const handleComplete = async () => {
    if (!lesson) return;
    setCompleting(true);
    try {
      await api.completeLesson(lesson.id, { difficulty_mode: difficulty, time_spent_seconds: 240 });
      onCourseUpdated();
      const idx = course.lessons.findIndex((l) => l.id === lesson.id);
      if (idx >= 0 && idx + 1 < course.lessons.length) {
        setSelectedLessonId(course.lessons[idx + 1].id);
      } else {
        setLesson({ ...lesson, learner_status: "completed" });
      }
    } finally {
      setCompleting(false);
    }
  };

  const handleBookmarkLesson = async () => {
    if (!lesson) return;
    await api.createBookmark({
      project_id: projectId,
      item_type: "lesson",
      item_id: lesson.id,
      title: lesson.title,
    });
    setBookmarked(true);
  };

  const groupedLevels = [1, 2, 3, 4, 5, 6]
    .map((lvl) => ({
      level: lvl,
      title: levelLabel(lvl),
      lessons: course.lessons.filter((l) => l.level === lvl),
    }))
    .filter((g) => g.lessons.length > 0);

  const visibleSteps = viewMode === "outline" ? steps : steps.slice(0, unlockedIndex + 1);
  const ktEval = lesson?.content_json?.kt_quality_evaluation;
  const progressPct = totalSteps > 0 ? Math.round(((unlockedIndex + 1) / totalSteps) * 100) : 100;

  return (
    <div className="flex h-[calc(100vh-8.5rem)] min-h-[600px] overflow-hidden rounded-xl border border-border bg-background">
      {/* Left Panel: Curriculum */}
      {leftOpen && (
        <aside
          className="shrink-0 border-r border-border bg-card/60 flex flex-col overflow-hidden"
          style={{ width: "18rem" }}
        >
          <div className="flex items-center justify-between border-b border-border px-3.5 py-2.5">
            <div>
              <p className="text-xs font-semibold">KT Onboarding Sessions</p>
              <p className="text-[11px] text-muted-foreground">
                {course.lessons.filter((l) => l.learner_status === "completed").length}/{course.lessons.length} completed
              </p>
            </div>
            <button
              onClick={() => setLeftOpen(false)}
              className="rounded p-1 text-muted-foreground hover:bg-secondary"
              title="Collapse sidebar"
            >
              <PanelLeftClose className="h-4 w-4" />
            </button>
          </div>

          <div className="border-b border-border p-2.5">
            <div className="grid grid-cols-3 rounded-lg bg-secondary p-0.5 text-[11px] font-medium">
              {(["beginner", "intermediate", "advanced"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setDifficulty(m)}
                  className={cn(
                    "rounded-md py-1 capitalize transition-colors",
                    difficulty === m
                      ? "bg-background text-foreground shadow-sm"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {m}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2.5 space-y-4">
            {groupedLevels.map((group) => (
              <div key={group.level} className="space-y-1">
                <p className="px-2 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {group.title}
                </p>
                {group.lessons.map((item) => {
                  const active = item.id === selectedLessonId;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelectedLessonId(item.id)}
                      className={cn(
                        "flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left text-xs transition-colors",
                        active
                          ? "bg-primary/12 text-primary font-medium"
                          : "text-foreground/85 hover:bg-secondary/60"
                      )}
                    >
                      {item.learner_status === "completed" ? (
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      ) : (
                        <Circle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      )}
                      <div className="min-w-0 flex-1">
                        <p className="line-clamp-2 leading-snug">{item.title}</p>
                        <div className="mt-1 flex items-center gap-1.5 text-[10px] text-muted-foreground">
                          <span>{item.estimated_minutes}m</span>
                          {item.is_outdated && (
                            <span className="inline-flex items-center gap-0.5 text-amber-500">
                              <AlertTriangle className="h-2.5 w-2.5" /> Code changed
                            </span>
                          )}
                        </div>
                      </div>
                    </button>
                  );
                })}
              </div>
            ))}
          </div>
        </aside>
      )}

      {/* Center Panel: Interactive Guided KT Session */}
      <section className="flex-1 min-w-0 flex flex-col overflow-hidden">
        {/* Session Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-card/50 px-4 py-2">
          <div className="flex items-center gap-2 min-w-0">
            {!leftOpen && (
              <Button size="xs" variant="ghost" onClick={() => setLeftOpen(true)}>
                <PanelLeftOpen className="h-4 w-4" />
              </Button>
            )}
            <span className="truncate text-xs font-medium text-muted-foreground">
              {lesson?.chapter_title || "Select a session"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {totalSteps > 0 && (
              <div className="inline-flex rounded-lg bg-secondary p-0.5 text-[11px] font-medium">
                <button
                  type="button"
                  onClick={() => setViewMode("guided")}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition-colors",
                    viewMode === "guided" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"
                  )}
                >
                  <MessageSquare className="h-3 w-3" /> Guided KT
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode("outline")}
                  className={cn(
                    "inline-flex items-center gap-1 rounded-md px-2.5 py-1 transition-colors",
                    viewMode === "outline" ? "bg-background text-foreground shadow-sm" : "text-muted-foreground"
                  )}
                >
                  <LayoutList className="h-3 w-3" /> Full Outline
                </button>
              </div>
            )}

            {lesson && (
              <Button size="xs" variant="ghost" onClick={handleBookmarkLesson}>
                <Bookmark className={cn("h-3.5 w-3.5", bookmarked && "fill-primary text-primary")} />
              </Button>
            )}
            {!rightOpen && (
              <Button size="xs" variant="outline" onClick={() => setRightOpen(true)}>
                <PanelRightOpen className="h-3.5 w-3.5" /> KT Tutor
              </Button>
            )}
          </div>
        </div>

        {/* Interactive Guided Progression Stream */}
        <div className="flex-1 overflow-y-auto p-6 lg:p-8">
          {loadingLesson || !lesson ? (
            <Spinner label="Preparing your senior-engineer KT session..." />
          ) : (
            <div className="mx-auto max-w-3xl space-y-6 pb-12">
              {/* Clean Lesson Header */}
              <div className="space-y-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="default">Level {lesson.level}</Badge>
                  <Badge className={difficultyBadgeVariant(lesson.difficulty)}>{lesson.difficulty}</Badge>
                  <Badge variant="outline">
                    <Clock className="h-3 w-3" /> {lesson.estimated_minutes} min
                  </Badge>
                  {ktEval && (
                    <Badge variant={ktEval.passed ? "success" : "warning"}>
                      Teaching Quality {Math.round(ktEval.overall_score * 100)}%
                    </Badge>
                  )}
                  {lesson.learner_status === "completed" && (
                    <Badge variant="success">
                      <CheckCircle2 className="h-3 w-3" /> Completed
                    </Badge>
                  )}
                </div>

                <h1 className="text-2xl font-bold tracking-tight">{lesson.title}</h1>

                {lesson.is_outdated && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-600 dark:text-amber-300">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    <p>{lesson.outdated_reason}</p>
                  </div>
                )}

                {totalSteps > 1 && viewMode === "guided" && (
                  <div className="space-y-1.5 pt-1">
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span>
                        Interactive KT Progress · Step {Math.min(unlockedIndex + 1, totalSteps)} of {totalSteps}
                      </span>
                      <span>{progressPct}%</span>
                    </div>
                    <ProgressBar value={progressPct} />
                  </div>
                )}
              </div>

              {/* Progressive KT Teaching Beats */}
              {visibleSteps.length > 0 ? (
                <div className="space-y-5">
                  {visibleSteps.map((step) => {
                    const isLatestVisible =
                      viewMode === "guided" && step.step_index === visibleSteps[visibleSteps.length - 1].step_index;
                    const cp = step.checkpoint;
                    const cpRes = cpResults[step.step_index];
                    const cpPassed = Boolean(cpRes?.is_correct || cpBypassed[step.step_index]);
                    const hasMoreSteps = step.step_index + 1 < totalSteps;

                    return (
                      <Card
                        key={step.step_index}
                        onClick={() => setActiveStepIndex(step.step_index)}
                        className={cn(
                          "p-6 space-y-4 transition-all",
                          isLatestVisible
                            ? "border-primary/40 shadow-md"
                            : "border-border/80 bg-card/70"
                        )}
                      >
                        {/* Step Heading */}
                        <div className="flex items-center justify-between gap-3">
                          <div className="flex items-center gap-2.5">
                            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primary/15 font-mono text-xs font-bold text-primary">
                              {step.step_index + 1}
                            </span>
                            <h2 className="text-base font-semibold tracking-tight">{step.title}</h2>
                          </div>
                          <Badge variant="outline" className="capitalize text-[10px] shrink-0">
                            {step.step_type}
                          </Badge>
                        </div>

                        {/* Conversational Senior-Engineer Narrative */}
                        <MarkdownRenderer content={step.narrative} />

                        {/* Contextual Visual Diagram (ER / Sequence / State / Architecture) */}
                        {step.diagram && step.diagram.mermaid && (
                          <div className="space-y-2 pt-1">
                            <MermaidDiagram chart={step.diagram.mermaid} />
                            {step.diagram.caption && (
                              <p className="text-center text-xs text-muted-foreground">
                                {step.diagram.caption}
                              </p>
                            )}
                          </div>
                        )}

                        {/* Compact Expandable Code References (zero citation clutter!) */}
                        {step.code_refs && step.code_refs.length > 0 && (
                          <div className="space-y-2 pt-1">
                            {step.code_refs.map((ref, rIdx) => (
                              <ExpandableCodeRef
                                key={rIdx}
                                codeRef={ref}
                                onOpenFile={onOpenFile}
                              />
                            ))}
                          </div>
                        )}

                        {/* Inline Interactive Checkpoint */}
                        {cp && (
                          <div className="rounded-xl border border-primary/25 bg-primary/5 p-4 space-y-3">
                            <div className="flex items-center justify-between gap-2">
                              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary">
                                <Sparkles className="h-3.5 w-3.5" />
                                Senior Engineer Check-In
                              </span>
                              {cp.interaction_type && (
                                <Badge variant="secondary" className="text-[10px]">
                                  {cp.interaction_type.replace(/_/g, " ")}
                                </Badge>
                              )}
                            </div>

                            <p className="text-sm font-medium text-foreground leading-relaxed">
                              {cp.prompt}
                            </p>

                            {!cpPassed && (
                              <div className="space-y-2.5">
                                <Textarea
                                  placeholder="Share your reasoning in your own words…"
                                  value={cpAnswers[step.step_index] || ""}
                                  onChange={(e) =>
                                    setCpAnswers((prev) => ({
                                      ...prev,
                                      [step.step_index]: e.target.value,
                                    }))
                                  }
                                />
                                <div className="flex flex-wrap items-center justify-between gap-2">
                                  <div className="flex items-center gap-2">
                                    <Button
                                      size="sm"
                                      loading={cpSubmitting === step.step_index}
                                      disabled={!(cpAnswers[step.step_index] || "").trim()}
                                      onClick={() => handleSubmitCheckpoint(step.step_index)}
                                    >
                                      Check My Understanding
                                    </Button>
                                    {cpRes && !cpRes.is_correct && (
                                      <Button
                                        size="sm"
                                        variant="ghost"
                                        onClick={() => {
                                          setCpResults((prev) => {
                                            const copy = { ...prev };
                                            delete copy[step.step_index];
                                            return copy;
                                          });
                                          setCpAnswers((prev) => ({ ...prev, [step.step_index]: "" }));
                                        }}
                                      >
                                        <RefreshCw className="h-3.5 w-3.5" /> Try Again
                                      </Button>
                                    )}
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      setCpBypassed((prev) => ({ ...prev, [step.step_index]: true }));
                                      if (hasMoreSteps) advanceToStep(step.step_index + 1);
                                    }}
                                    className="text-[11px] text-muted-foreground hover:text-foreground hover:underline"
                                  >
                                    Reveal explanation & skip
                                  </button>
                                </div>
                              </div>
                            )}

                            {/* Checkpoint Feedback */}
                            {cpRes && (
                              <div
                                className={cn(
                                  "rounded-lg border p-3.5 text-xs space-y-2",
                                  cpRes.is_correct
                                    ? "border-emerald-500/40 bg-emerald-500/10"
                                    : "border-amber-500/40 bg-amber-500/10"
                                )}
                              >
                                <p className="inline-flex items-center gap-1.5 font-semibold">
                                  {cpRes.is_correct ? (
                                    <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                                  ) : (
                                    <XCircle className="h-4 w-4 text-amber-500" />
                                  )}
                                  {cpRes.is_correct ? "Spot on — great mental model!" : "Let's rethink one part together"}
                                </p>
                                <p className="text-foreground/90 leading-relaxed">{cpRes.feedback}</p>
                                {!cpRes.is_correct && cpRes.simpler_analogy && (
                                  <p className="text-muted-foreground">
                                    <strong>Simpler analogy:</strong> {cpRes.simpler_analogy}
                                  </p>
                                )}
                                {!cpRes.is_correct && cpRes.follow_up_hint && (
                                  <p className="text-muted-foreground">
                                    <strong>Hint:</strong> {cpRes.follow_up_hint}
                                  </p>
                                )}
                              </div>
                            )}

                            {cpBypassed[step.step_index] && !cpRes?.is_correct && cp.correct_explanation && (
                              <div className="rounded-lg border border-border bg-background/70 p-3 text-xs text-muted-foreground">
                                <strong className="text-foreground">Senior Engineer Takeaway:</strong>{" "}
                                {cp.correct_explanation}
                              </div>
                            )}
                          </div>
                        )}

                        {/* Step-level Conversational Controls + Continue Button (shown on active step) */}
                        {isLatestVisible && (
                          <div className="space-y-3 border-t border-border pt-3">
                            <div className="flex flex-wrap gap-1.5">
                              {STEP_CONVERSATIONAL_CONTROLS.map((ctrl) => (
                                <button
                                  key={ctrl.action}
                                  type="button"
                                  onClick={() => {
                                    setRightOpen(true);
                                    setRightTab("tutor");
                                    setActiveStepIndex(step.step_index);
                                    setTutorTrigger({
                                      action: ctrl.action,
                                      prompt: ctrl.promptFor(step),
                                    });
                                  }}
                                  className="rounded-full border border-border bg-secondary/50 px-2.5 py-1 text-[11px] font-medium text-muted-foreground transition-colors hover:border-primary/50 hover:bg-primary/10 hover:text-primary"
                                >
                                  {ctrl.label}
                                </button>
                              ))}
                            </div>

                            {hasMoreSteps && (!cp || cpPassed) && (
                              <div className="flex justify-end">
                                <Button
                                  size="md"
                                  onClick={() => advanceToStep(step.step_index + 1)}
                                >
                                  Continue to Step {step.step_index + 2}
                                  <ArrowRight className="h-4 w-4" />
                                </Button>
                              </div>
                            )}
                          </div>
                        )}
                      </Card>
                    );
                  })}
                </div>
              ) : (
                /* Fallback for legacy lessons generated before kt_steps */
                <Card className="p-6 space-y-3">
                  <MarkdownRenderer
                    content={
                      lesson.content_json.how_it_works_in_system ||
                      lesson.content_json.why_it_exists ||
                      lesson.learning_objective
                    }
                  />
                  <p className="text-xs text-muted-foreground">
                    Tip: Click <strong>Re-Index Full</strong> in the top bar to upgrade this project to interactive step-by-step KT sessions.
                  </p>
                </Card>
              )}

              {/* End-of-Session Quiz & Complete Session */}
              {(viewMode === "outline" || unlockedIndex >= Math.max(0, totalSteps - 1)) && (
                <div className="space-y-4 pt-2">
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-card/60 p-4">
                    <div className="space-y-0.5">
                      <p className="text-sm font-semibold">Ready to solidify this KT session?</p>
                      <p className="text-xs text-muted-foreground">
                        Optionally take a deeper system-understanding quiz or continue to the next session.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => setShowQuiz((v) => !v)}
                      >
                        <HelpCircle className="h-3.5 w-3.5" />
                        {showQuiz ? "Hide Deep Quiz" : "Take Deep Quiz"}
                      </Button>
                      <Button size="md" loading={completing} onClick={handleComplete}>
                        <CheckCircle2 className="h-4 w-4" />
                        {lesson.learner_status === "completed"
                          ? "Completed — Next Session"
                          : "Complete & Next Session"}
                        <ChevronRight className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>

                  {showQuiz && (
                    <QuizPanel
                      lessonId={lesson.id}
                      difficulty={difficulty}
                      onMasteryUpdated={onCourseUpdated}
                    />
                  )}
                </div>
              )}

              <div ref={stepEndRef} />
            </div>
          )}
        </div>
      </section>

      {/* Right Panel: Step-Aware Senior-Engineer KT Tutor + Domain Glossary */}
      {rightOpen && (
        <aside className="hidden xl:flex w-96 shrink-0 flex-col border-l border-border bg-card overflow-hidden">
          <div className="flex items-center justify-between border-b border-border px-2.5 py-1.5">
            <div className="flex gap-1">
              <button
                type="button"
                onClick={() => setRightTab("tutor")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium",
                  rightTab === "tutor"
                    ? "bg-primary/12 text-primary"
                    : "text-muted-foreground hover:bg-secondary"
                )}
              >
                <Sparkles className="h-3.5 w-3.5" /> Senior Engineer Tutor
              </button>
              <button
                type="button"
                onClick={() => setRightTab("glossary")}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-medium",
                  rightTab === "glossary"
                    ? "bg-primary/12 text-primary"
                    : "text-muted-foreground hover:bg-secondary"
                )}
              >
                <BookOpen className="h-3.5 w-3.5" /> Domain Terms ({glossary.length})
              </button>
            </div>
            <button
              onClick={() => setRightOpen(false)}
              className="rounded p-1 text-muted-foreground hover:bg-secondary"
              title="Collapse tutor panel"
            >
              <PanelRightClose className="h-4 w-4" />
            </button>
          </div>

          <div className="flex-1 min-h-0 overflow-hidden">
            {rightTab === "tutor" ? (
              <TutorPanel
                projectId={projectId}
                lessonId={lesson?.id}
                lessonTitle={
                  steps[activeStepIndex]
                    ? `${lesson?.title} · Step ${activeStepIndex + 1}`
                    : lesson?.title
                }
                currentStepIndex={activeStepIndex}
                difficultyMode={difficulty}
                initialPrompt={tutorTrigger?.prompt || null}
                initialAction={tutorTrigger?.action || "question"}
                onClearInitialPrompt={() => setTutorTrigger(null)}
                onOpenFile={onOpenFile}
                compact
              />
            ) : (
              <div className="h-full overflow-y-auto p-3.5 space-y-3">
                {glossary.map((g) => (
                  <Card key={g.id} className="p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold truncate">{g.term}</p>
                      <Badge variant="outline" className="text-[10px] shrink-0">
                        {g.category.replace("_", " ")}
                      </Badge>
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {g.beginner_definition}
                    </p>
                  </Card>
                ))}
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
}
