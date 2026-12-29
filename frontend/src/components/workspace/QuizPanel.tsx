"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, HelpCircle, RefreshCw, Sparkles, XCircle } from "lucide-react";
import { api, QuizAttemptResult, QuizQuestion } from "@/lib/api";
import { Badge, Button, Card, Textarea } from "@/components/ui/primitives";
import { CodeBlock } from "@/components/CodeBlock";

export function QuizPanel({
  lessonId,
  difficulty,
  onMasteryUpdated,
}: {
  lessonId: string;
  difficulty: string;
  onMasteryUpdated?: () => void;
}) {
  const [questions, setQuestions] = useState<QuizQuestion[]>([]);
  const [loading, setLoading] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, QuizAttemptResult>>({});
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  useEffect(() => {
    setQuestions([]);
    setAnswers({});
    setResults({});
    api
      .listQuiz(lessonId)
      .then(setQuestions)
      .catch(() => {});
  }, [lessonId]);

  const handleGenerate = async () => {
    setLoading(true);
    try {
      const qs = await api.generateQuiz(lessonId, difficulty, 4);
      setQuestions(qs);
      setAnswers({});
      setResults({});
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (q: QuizQuestion) => {
    const ans = (answers[q.id] || "").trim();
    if (!ans) return;
    setSubmittingId(q.id);
    try {
      const res = await api.submitQuiz(q.id, ans);
      setResults((prev) => ({ ...prev, [q.id]: res }));
      onMasteryUpdated?.();
    } finally {
      setSubmittingId(null);
    }
  };

  return (
    <Card className="p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <HelpCircle className="h-4 w-4 text-primary" />
          <h3 className="text-sm font-semibold">Interactive Knowledge Check & Quiz</h3>
          <Badge variant="secondary">{difficulty}</Badge>
        </div>
        <Button size="sm" variant="outline" loading={loading} onClick={handleGenerate}>
          <Sparkles className="h-3.5 w-3.5" />
          {questions.length ? "Generate Fresh Quiz" : "Start Lesson Quiz"}
        </Button>
      </div>

      {questions.length === 0 ? (
        <p className="text-xs text-muted-foreground">
          Test your real system understanding (module ownership, execution flows, failure behavior, and
          change impact—never language syntax trivia) grounded directly in this codebase.
        </p>
      ) : (
        <div className="space-y-4">
          {questions.map((q, idx) => {
            const res = results[q.id];
            const isChoice = q.options && q.options.length > 0;
            return (
              <div key={q.id} className="rounded-lg border border-border bg-background/60 p-4 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-primary">
                    Question {idx + 1} · {q.question_type.replace("_", " ")}
                  </span>
                  {q.source_reference?.file_path && (
                    <span className="font-mono text-[11px] text-muted-foreground">
                      {q.source_reference.file_path}
                    </span>
                  )}
                </div>

                <p className="text-sm font-medium">{q.prompt}</p>

                {q.code_snippet && (
                  <CodeBlock code={q.code_snippet} filePath={q.source_reference?.file_path} />
                )}

                {isChoice ? (
                  <div className="grid gap-2">
                    {q.options.map((opt) => {
                      const selected = answers[q.id] === opt;
                      return (
                        <button
                          key={opt}
                          type="button"
                          onClick={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                          className={`rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                            selected
                              ? "border-primary bg-primary/12 text-foreground font-medium"
                              : "border-border hover:bg-secondary/50"
                          }`}
                        >
                          {opt}
                        </button>
                      );
                    })}
                  </div>
                ) : (
                  <Textarea
                    placeholder="Explain in your own words…"
                    value={answers[q.id] || ""}
                    onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  />
                )}

                <div className="flex items-center gap-2">
                  <Button
                    size="sm"
                    loading={submittingId === q.id}
                    disabled={!(answers[q.id] || "").trim()}
                    onClick={() => handleSubmit(q)}
                  >
                    Check Answer
                  </Button>
                  {res && !res.is_correct && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => {
                        setResults((prev) => {
                          const next = { ...prev };
                          delete next[q.id];
                          return next;
                        });
                        setAnswers((prev) => ({ ...prev, [q.id]: "" }));
                      }}
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Try Again
                    </Button>
                  )}
                </div>

                {res && (
                  <div
                    className={`rounded-lg border p-3.5 text-xs space-y-2 ${
                      res.is_correct
                        ? "border-emerald-500/40 bg-emerald-500/10"
                        : "border-amber-500/40 bg-amber-500/10"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="inline-flex items-center gap-1.5 font-semibold">
                        {res.is_correct ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                        ) : (
                          <XCircle className="h-4 w-4 text-amber-500" />
                        )}
                        {res.is_correct ? "Correct!" : "Let's clarify this"}
                      </span>
                      {res.updated_mastery?.confidence !== undefined && (
                        <Badge variant="outline">
                          Concept confidence: {Math.round(res.updated_mastery.confidence * 100)}% (
                          {res.updated_mastery.status})
                        </Badge>
                      )}
                    </div>
                    <p className="text-foreground/90">{res.feedback}</p>
                    {!res.is_correct && (
                      <>
                        <p>
                          <strong>Correct answer:</strong> {res.correct_answer}
                        </p>
                        {res.identified_misunderstanding && (
                          <p>
                            <strong>Likely misunderstanding:</strong> {res.identified_misunderstanding}
                          </p>
                        )}
                        {res.simpler_example && (
                          <p>
                            <strong>Simpler way to picture it:</strong> {res.simpler_example}
                          </p>
                        )}
                      </>
                    )}
                    <p className="text-muted-foreground italic">{res.next_recommendation}</p>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
