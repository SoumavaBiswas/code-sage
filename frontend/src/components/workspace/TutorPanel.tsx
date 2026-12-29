"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  FileCode2,
  Send,
  Sparkles,
  CheckCircle2,
  MessageSquarePlus,
} from "lucide-react";
import { api, TutorMessage } from "@/lib/api";
import { Badge, Button, Input } from "@/components/ui/primitives";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";

const QUICK_ACTIONS: Array<{ id: string; label: string; prompt: string }> = [
  { id: "explain_domain", label: "Explain business domain meaning", prompt: "Explain what the key business terms here mean in the real-world industry first, and then how this codebase represents them." },
  { id: "explain_simpler", label: "Explain more simply", prompt: "Explain this concept more simply with a relatable business scenario." },
  { id: "show_diagram", label: "Show architecture diagram", prompt: "Show me a Mermaid diagram illustrating how these components and entities relate." },
  { id: "trace_flow", label: "Show execution flow", prompt: "Trace the end-to-end execution flow across API, service, persistence, and integrations." },
  { id: "line_by_line", label: "Walk through implementation", prompt: "Walk me through the actual code responsibilities and handoffs here." },
  { id: "why_chosen", label: "Why does it exist?", prompt: "Why does this component exist separately, and what architectural trade-offs does it make?" },
  { id: "why_tech_chosen", label: "Why this technology?", prompt: "Why was this technology/infrastructure chosen for this system, and what problem does it solve?" },
  { id: "tech_alternatives", label: "What are the alternatives?", prompt: "What alternative technologies or patterns could replace this, and what are the trade-offs?" },
  { id: "what_if_fails", label: "What if this service fails?", prompt: "What happens if this component or its downstream dependency fails in production?" },
  { id: "connect_previous", label: "Connect to another service", prompt: "How does this connect to the surrounding components or services in the workflow?" },
  { id: "what_to_improve", label: "What could be improved?", prompt: "As a Principal Architect, what limitations or technical debt stand out here and how would you improve them?" },
  { id: "where_to_change", label: "Where to implement a change?", prompt: "If a new product requirement arrives in this area, which exact directories, models, services, and tests should I update?" },
  { id: "where_to_debug", label: "Where to debug?", prompt: "If this workflow breaks or produces wrong results, where should I investigate first?" },
];

export function TutorPanel({
  projectId,
  lessonId,
  lessonTitle,
  currentStepIndex,
  difficultyMode,
  initialPrompt,
  initialAction = "question",
  onClearInitialPrompt,
  onOpenFile,
  compact = false,
}: {
  projectId: string;
  lessonId?: string | null;
  lessonTitle?: string | null;
  currentStepIndex?: number | null;
  difficultyMode: "beginner" | "intermediate" | "advanced";
  initialPrompt?: string | null;
  initialAction?: string;
  onClearInitialPrompt?: () => void;
  onOpenFile?: (filePath: string) => void;
  compact?: boolean;
}) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<TutorMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .conversations(projectId, lessonId || undefined)
      .then((convs) => {
        if (cancelled) return;
        if (convs.length > 0) {
          setConversationId(convs[0].id);
          setMessages(convs[0].messages || []);
        } else {
          setConversationId(null);
          setMessages([]);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [projectId, lessonId]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, streaming]);

  const sendMessage = async (text: string, actionType = "question") => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setError(null);
    setInput("");

    const tempUserId = `u_${Date.now()}`;
    const tempAsstId = `a_${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: conversationId || "",
        role: "user",
        content: trimmed,
        action_type: actionType,
        code_references: [],
        created_at: new Date().toISOString(),
      },
      {
        id: tempAsstId,
        conversation_id: conversationId || "",
        role: "assistant",
        content: "",
        action_type: actionType,
        code_references: [],
        created_at: new Date().toISOString(),
      },
    ]);

    setStreaming(true);
    try {
      await api.tutorChatStream(
        {
          project_id: projectId,
          lesson_id: lessonId || null,
          conversation_id: conversationId,
          message: trimmed,
          action_type: actionType,
          difficulty_mode: difficultyMode,
          current_step_index: currentStepIndex ?? null,
        },
        {
          onMeta: (meta) => {
            if (meta.conversation_id) setConversationId(meta.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAsstId
                  ? {
                      ...m,
                      id: meta.message_id || m.id,
                      conversation_id: meta.conversation_id || m.conversation_id,
                      code_references: meta.code_references || [],
                      evaluation_scores: meta.evaluation_scores || {},
                    }
                  : m
              )
            );
          },
          onDelta: (chunk) => {
            setMessages((prev) =>
              prev.map((m, idx) =>
                idx === prev.length - 1 && m.role === "assistant"
                  ? { ...m, content: m.content + chunk }
                  : m
              )
            );
          },
        }
      );
    } catch (err: any) {
      setError(err.message || "Tutor failed to respond.");
      setMessages((prev) => prev.filter((m) => m.id !== tempAsstId));
    } finally {
      setStreaming(false);
    }
  };

  useEffect(() => {
    if (initialPrompt) {
      sendMessage(initialPrompt, initialAction || "question");
      onClearInitialPrompt?.();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialPrompt]);

  return (
    <div className="flex h-full flex-col bg-card">
      {/* Header */}
      <div className="flex items-center justify-between border-b border-border px-3.5 py-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <div className="flex h-6 w-6 items-center justify-center rounded-md bg-primary/15 text-primary shrink-0">
            <Sparkles className="h-3.5 w-3.5" />
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold">AI Codebase Tutor</p>
            <p className="truncate text-[11px] text-muted-foreground">
              {lessonTitle ? `Context: ${lessonTitle}` : "Whole-project context"} · {difficultyMode}
            </p>
          </div>
        </div>
        <Button
          size="xs"
          variant="ghost"
          title="Start fresh conversation"
          onClick={() => {
            setConversationId(null);
            setMessages([]);
          }}
        >
          <MessageSquarePlus className="h-3.5 w-3.5" />
        </Button>
      </div>

      {/* Quick Tutor Controls */}
      <div className="border-b border-border px-3 py-2">
        <div className="flex flex-wrap gap-1.5">
          {(compact ? QUICK_ACTIONS.slice(0, 6) : QUICK_ACTIONS).map((act) => (
            <button
              key={act.id}
              type="button"
              disabled={streaming}
              onClick={() => sendMessage(act.prompt, act.id)}
              className="rounded-full border border-border bg-secondary/50 px-2.5 py-1 text-[11px] font-medium text-foreground transition-colors hover:border-primary/50 hover:bg-primary/10 hover:text-primary disabled:opacity-50"
            >
              {act.label}
            </button>
          ))}
        </div>
        {compact && (
          <details className="mt-1.5">
            <summary className="cursor-pointer text-[11px] text-muted-foreground hover:text-foreground">
              More tutor actions…
            </summary>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {QUICK_ACTIONS.slice(6).map((act) => (
                <button
                  key={act.id}
                  type="button"
                  disabled={streaming}
                  onClick={() => sendMessage(act.prompt, act.id)}
                  className="rounded-full border border-border bg-secondary/50 px-2.5 py-1 text-[11px] font-medium hover:border-primary/50 hover:bg-primary/10 hover:text-primary"
                >
                  {act.label}
                </button>
              ))}
            </div>
          </details>
        )}
      </div>

      {/* Messages */}
      <div ref={scrollRef} className="flex-1 space-y-4 overflow-y-auto p-3.5">
        {messages.length === 0 && (
          <div className="rounded-xl border border-dashed border-border bg-secondary/30 p-4 text-center space-y-2">
            <p className="text-xs font-semibold">Ask anything about this codebase</p>
            <p className="text-xs text-muted-foreground">
              I remember your previous lessons, explain jargon with simple analogies, and cite verified file
              paths and line numbers.
            </p>
          </div>
        )}

        {messages.map((m) => (
          <div
            key={m.id}
            className={`flex flex-col gap-1.5 ${m.role === "user" ? "items-end" : "items-start"}`}
          >
            <div
              className={`max-w-[94%] rounded-xl px-3.5 py-2.5 ${
                m.role === "user"
                  ? "bg-primary text-primary-foreground text-xs"
                  : "border border-border bg-background/80 w-full"
              }`}
            >
              {m.role === "user" ? (
                <p className="whitespace-pre-wrap">{m.content}</p>
              ) : m.content ? (
                <MarkdownRenderer content={m.content} />
              ) : (
                <span className="text-xs text-muted-foreground animate-pulse">Thinking with codebase context…</span>
              )}
            </div>

            {m.role === "assistant" && m.code_references && m.code_references.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 px-1">
                {m.code_references.map((ref, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => onOpenFile?.(ref.file_path)}
                    className="inline-flex items-center gap-1 rounded-md border border-border bg-secondary/60 px-2 py-0.5 font-mono text-[10px] text-muted-foreground hover:border-primary hover:text-primary"
                  >
                    <FileCode2 className="h-3 w-3" />
                    {ref.file_path}:{ref.start_line}-{ref.end_line}
                    {ref.verified && <CheckCircle2 className="h-2.5 w-2.5 text-emerald-500" />}
                  </button>
                ))}
                {m.evaluation_scores?.faithfulness !== undefined && (
                  <Badge variant="outline" className="text-[10px] py-0">
                    Grounded {Math.round(m.evaluation_scores.faithfulness * 100)}%
                  </Badge>
                )}
              </div>
            )}
          </div>
        ))}
        {error && <p className="text-xs text-destructive">{error}</p>}
      </div>

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage(input, "question");
        }}
        className="border-t border-border p-3 flex gap-2"
      >
        <Input
          placeholder="Ask a follow-up question…"
          value={input}
          disabled={streaming}
          onChange={(e) => setInput(e.target.value)}
        />
        <Button type="submit" size="md" loading={streaming} disabled={!input.trim()}>
          <Send className="h-3.5 w-3.5" />
        </Button>
      </form>
    </div>
  );
}
