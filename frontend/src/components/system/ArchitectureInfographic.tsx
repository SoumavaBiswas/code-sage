"use client";

import React, { useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  Box,
  ChevronDown,
  ChevronRight,
  Cloud,
  Code2,
  Cpu,
  Database,
  FolderTree,
  Globe,
  Layers,
  Maximize2,
  Minimize2,
  Moon,
  Radio,
  RotateCcw,
  Server,
  Shield,
  Sparkles,
  Sun,
  Terminal,
  Workflow,
  X,
  Zap,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge, Button } from "@/components/ui/primitives";
import { MermaidDiagram } from "@/components/MermaidDiagram";

type ViewMode = "simple" | "deep" | "mermaid";

interface SelectedNodeInfo {
  id: string;
  name: string;
  subtitle?: string;
  category: string;
  description: string;
  why_it_exists?: string;
  bullets?: string[];
  repository?: string;
  directory?: string;
  communicates_with?: string[];
  data_handled?: string[];
  key_files?: string[];
  key_symbols?: Array<{ name: string; type: string; file_path: string; start_line: number }>;
}

const ACCENT_PALETTE: Record<string, { header: string; lightBg: string; dot: string; text: string }> = {
  blue: { header: "#2563eb", lightBg: "#eff6ff", dot: "#2563eb", text: "#1d4ed8" },
  indigo: { header: "#4338ca", lightBg: "#eef2ff", dot: "#4f46e5", text: "#3730a3" },
  teal: { header: "#0d9488", lightBg: "#f0fdfa", dot: "#0d9488", text: "#0f766e" },
  orange: { header: "#ea580c", lightBg: "#fff7ed", dot: "#f97316", text: "#c2410c" },
  cyan: { header: "#0284c7", lightBg: "#f0f9ff", dot: "#06b6d4", text: "#0369a1" },
  purple: { header: "#6d28d9", lightBg: "#f5f3ff", dot: "#7c3aed", text: "#5b21b6" },
  pink: { header: "#db2777", lightBg: "#fdf2f8", dot: "#ec4899", text: "#be185d" },
  red: { header: "#dc2626", lightBg: "#fef2f2", dot: "#ef4444", text: "#b91c1c" },
  emerald: { header: "#16a34a", lightBg: "#f0fdf4", dot: "#22c55e", text: "#15803d" },
  amber: { header: "#d97706", lightBg: "#fffbeb", dot: "#f59e0b", text: "#b45309" },
  slate: { header: "#475569", lightBg: "#f8fafc", dot: "#64748b", text: "#334155" },
};

function accentFor(name?: string) {
  return ACCENT_PALETTE[(name || "indigo").toLowerCase()] || ACCENT_PALETTE.indigo;
}

function CardSvgIcon({ icon, x, y }: { icon: string; x: number; y: number }) {
  // Crisp minimalist 14x14 white SVG glyphs positioned inside colored card header
  return (
    <g transform={`translate(${x}, ${y})`} stroke="#ffffff" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round">
      {icon === "web" && (
        <>
          <rect x="1" y="2" width="12" height="10" rx="2" />
          <line x1="1" y1="5" x2="13" y2="5" />
        </>
      )}
      {icon === "api" && (
        <>
          <rect x="1.5" y="1.5" width="11" height="4.5" rx="1" />
          <rect x="1.5" y="8" width="11" height="4.5" rx="1" />
          <circle cx="4" cy="3.8" r="0.6" fill="#ffffff" />
          <circle cx="4" cy="10.2" r="0.6" fill="#ffffff" />
        </>
      )}
      {(icon === "worker" || icon === "pipeline") && (
        <>
          <polygon points="8,1 3,8 7.5,8 6,13 11,6 6.5,6" fill="#ffffff" stroke="none" />
        </>
      )}
      {icon === "phone" && (
        <path d="M3 2.5h2.5l1 3-1.5 1a8 8 0 0 0 3.5 3.5l1-1.5 3 1V12a1 1 0 0 1-1 1A10 10 0 0 1 2 3.5a1 1 0 0 1 1-1z" />
      )}
      {icon === "ws" && (
        <>
          <path d="M2 5h10M9 2l3 3-3 3" />
          <path d="M12 10H2M5 7l-3 3 3 3" />
        </>
      )}
      {(icon === "brain" || icon === "sparkles") && (
        <>
          <path d="M7 1.5l1.3 3.4 3.4 1.3-3.4 1.3L7 10.9 5.7 7.5 2.3 6.2l3.4-1.3z" fill="#ffffff" stroke="none" />
          <circle cx="11.5" cy="11" r="1.2" fill="#ffffff" stroke="none" />
        </>
      )}
      {icon === "mic" && (
        <>
          <rect x="4.5" y="1.5" width="5" height="7" rx="2.5" />
          <path d="M2.5 7.5a4.5 4.5 0 0 0 9 0M7 12v1.5" />
        </>
      )}
      {icon === "speaker" && (
        <>
          <polygon points="2,5.5 5,5.5 8.5,2.5 8.5,11.5 5,8.5 2,8.5" fill="#ffffff" stroke="none" />
          <path d="M10.5 4.8a3.5 3.5 0 0 1 0 4.4" />
        </>
      )}
      {(icon === "db" || icon === "storage") && (
        <>
          <ellipse cx="7" cy="3" rx="5" ry="1.8" />
          <path d="M2 3v8c0 1 2.2 1.8 5 1.8s5-.8 5-1.8V3" />
          <path d="M2 7c0 1 2.2 1.8 5 1.8s5-.8 5-1.8" />
        </>
      )}
      {(icon === "cache" || icon === "queue") && (
        <>
          <path d="M2 4l5-2.5L12 4 7 6.5 2 4z" />
          <path d="M2 7.5L7 10l5-2.5" />
          <path d="M2 10.5L7 13l5-2.5" />
        </>
      )}
      {icon === "graph" && (
        <>
          <circle cx="3.5" cy="3.5" r="1.7" />
          <circle cx="10.5" cy="3.5" r="1.7" />
          <circle cx="7" cy="10.5" r="1.7" />
          <line x1="5" y1="4.5" x2="6.2" y2="9" />
          <line x1="9" y1="4.5" x2="7.8" y2="9" />
        </>
      )}
      {icon === "analytics" && (
        <>
          <line x1="2" y1="12" x2="12" y2="12" />
          <rect x="3" y="7" width="2" height="5" fill="#ffffff" stroke="none" />
          <rect x="6.2" y="4.5" width="2" height="7.5" fill="#ffffff" stroke="none" />
          <rect x="9.4" y="2.5" width="2" height="9.5" fill="#ffffff" stroke="none" />
        </>
      )}
      {icon === "message" && (
        <path d="M2 3.5A1.5 1.5 0 0 1 3.5 2h7A1.5 1.5 0 0 1 12 3.5v5A1.5 1.5 0 0 1 10.5 10H6l-3 2.5V10h-.5A1.5 1.5 0 0 1 2 8.5v-5z" />
      )}
      {!["web", "api", "worker", "pipeline", "phone", "ws", "brain", "sparkles", "mic", "speaker", "db", "storage", "cache", "queue", "graph", "analytics", "message"].includes(icon) && (
        <rect x="2" y="2" width="10" height="10" rx="2" />
      )}
    </g>
  );
}

function LayerIcon({ layer, className = "h-4 w-4" }: { layer: string; className?: string }) {
  const low = (layer || "").toLowerCase();
  if (low.includes("frontend") || low.includes("ui")) return <Globe className={className} />;
  if (low.includes("persist") || low.includes("data")) return <Database className={className} />;
  if (low.includes("async") || low.includes("worker") || low.includes("messag")) return <Zap className={className} />;
  if (low.includes("integrat") || low.includes("external")) return <Cloud className={className} />;
  if (low.includes("cli")) return <Terminal className={className} />;
  if (low.includes("api") || low.includes("transport")) return <Server className={className} />;
  return <Box className={className} />;
}

function InfraIcon({ group, className = "h-4 w-4" }: { group: string; className?: string }) {
  const low = group.toLowerCase();
  if (low.includes("database") || low.includes("storage")) return <Database className={className} />;
  if (low.includes("cache") || low.includes("messag")) return <Radio className={className} />;
  if (low.includes("ai") || low.includes("ml")) return <Cpu className={className} />;
  if (low.includes("container") || low.includes("edge")) return <Layers className={className} />;
  if (low.includes("ci/cd")) return <Shield className={className} />;
  return <Server className={className} />;
}

/**
 * Executive Solution-Architecture Flow Board SVG Renderer
 * Renders crisp color-headed cards grouped in subtle architectural zone boxes
 * (Client -> Application -> AI/Core Services, Data Layer, Post-Processing & Integrations)
 * with clean orthogonal routed connectors and zero text/arrow overlap.
 */
function SolutionFlowBoardSvg({
  flowBoard,
  boardLight,
  selectedId,
  highlightedIds,
  onSelectCard,
}: {
  flowBoard: any;
  boardLight: boolean;
  selectedId: string | null;
  highlightedIds: Set<string>;
  onSelectCard: (card: any) => void;
}) {
  const cards: any[] = flowBoard?.cards || [];
  const edges: any[] = flowBoard?.edges || [];
  const zonesMeta: Record<string, string> = useMemo(() => {
    const map: Record<string, string> = {};
    for (const z of flowBoard?.zones || []) map[z.id] = z.label;
    return map;
  }, [flowBoard]);

  const layout = useMemo(() => {
    const clientCards = cards.filter((c) => c.zone === "client");
    const appCards = cards.filter((c) => c.zone === "application");
    const svcCards = cards.filter((c) => c.zone === "services");
    const dataCards = cards.filter((c) => c.zone === "data");
    const downCards = cards.filter((c) => c.zone === "downstream");

    const hubSvc = svcCards.find((c) => c.id === "svc_orchestrator");
    const leafSvcs = hubSvc ? svcCards.filter((c) => c.id !== "svc_orchestrator") : svcCards;

    const CARD_W = 166;
    const CARD_H = 122;
    const LEAF_W = 168;
    const LEAF_H = 88;
    const GAP_X = 34;
    const GAP_Y = 14;
    const ZONE_PAD_X = 16;
    const ZONE_PAD_TOP = 30;
    const ZONE_PAD_BOT = 16;
    const ZONE_GAP_X = 24;
    const OUTER_X = 22;
    const TOP_Y = 76;

    const positions: Record<string, { x: number; y: number; w: number; h: number; card: any }> = {};
    const zoneBoxes: Array<{ id: string; label: string; x: number; y: number; w: number; h: number; tint: string; border: string }> = [];

    // Compute Top Row height (tall enough for stacked AI leaf cards if 2-3 leaves exist)
    const leafStackH =
      hubSvc && leafSvcs.length > 0
        ? leafSvcs.length * LEAF_H + (leafSvcs.length - 1) * GAP_Y
        : CARD_H;
    const topInnerH = Math.max(CARD_H, leafStackH);
    const topZoneH = ZONE_PAD_TOP + topInnerH + ZONE_PAD_BOT;

    let cursorX = OUTER_X;

    // 1. CLIENT LAYER
    if (clientCards.length > 0) {
      const zw = ZONE_PAD_X * 2 + clientCards.length * CARD_W + (clientCards.length - 1) * GAP_X;
      zoneBoxes.push({
        id: "client",
        label: zonesMeta.client || "CLIENT LAYER",
        x: cursorX,
        y: TOP_Y,
        w: zw,
        h: topZoneH,
        tint: boardLight ? "#f8fbff" : "#0f172a",
        border: boardLight ? "#dbeafe" : "#1e3a5f",
      });
      const cy = TOP_Y + ZONE_PAD_TOP + (topInnerH - CARD_H) / 2;
      clientCards.forEach((c, idx) => {
        positions[c.id] = { x: cursorX + ZONE_PAD_X + idx * (CARD_W + GAP_X), y: cy, w: CARD_W, h: CARD_H, card: c };
      });
      cursorX += zw + ZONE_GAP_X;
    }

    // 2. APPLICATION LAYER
    const appStartX = cursorX;
    if (appCards.length > 0) {
      const zw = ZONE_PAD_X * 2 + appCards.length * CARD_W + (appCards.length - 1) * GAP_X;
      zoneBoxes.push({
        id: "application",
        label: zonesMeta.application || "APPLICATION LAYER",
        x: cursorX,
        y: TOP_Y,
        w: zw,
        h: topZoneH,
        tint: boardLight ? "#f8fafc" : "#111827",
        border: boardLight ? "#e2e8f0" : "#1f2937",
      });
      const cy = TOP_Y + ZONE_PAD_TOP + (topInnerH - CARD_H) / 2;
      appCards.forEach((c, idx) => {
        positions[c.id] = { x: cursorX + ZONE_PAD_X + idx * (CARD_W + GAP_X), y: cy, w: CARD_W, h: CARD_H, card: c };
      });
      cursorX += zw + ZONE_GAP_X;
    }

    // 3. AI / CORE SERVICES LAYER
    const svcStartX = cursorX;
    if (svcCards.length > 0) {
      if (hubSvc && leafSvcs.length > 0) {
        const zw = ZONE_PAD_X * 2 + CARD_W + 46 + LEAF_W;
        zoneBoxes.push({
          id: "services",
          label: zonesMeta.services || "AI SERVICES",
          x: cursorX,
          y: TOP_Y,
          w: zw,
          h: topZoneH,
          tint: boardLight ? "#faf8ff" : "#17112b",
          border: boardLight ? "#e9d5ff" : "#3b2366",
        });
        const hubY = TOP_Y + ZONE_PAD_TOP + (topInnerH - CARD_H) / 2;
        positions[hubSvc.id] = { x: cursorX + ZONE_PAD_X, y: hubY, w: CARD_W, h: CARD_H, card: hubSvc };
        const stackStartY = TOP_Y + ZONE_PAD_TOP + (topInnerH - leafStackH) / 2;
        leafSvcs.forEach((c, idx) => {
          positions[c.id] = {
            x: cursorX + ZONE_PAD_X + CARD_W + 46,
            y: stackStartY + idx * (LEAF_H + GAP_Y),
            w: LEAF_W,
            h: LEAF_H,
            card: c,
          };
        });
        cursorX += zw;
      } else {
        const zw = ZONE_PAD_X * 2 + svcCards.length * CARD_W + (svcCards.length - 1) * GAP_X;
        zoneBoxes.push({
          id: "services",
          label: zonesMeta.services || "CORE SERVICES",
          x: cursorX,
          y: TOP_Y,
          w: zw,
          h: topZoneH,
          tint: boardLight ? "#faf8ff" : "#17112b",
          border: boardLight ? "#e9d5ff" : "#3b2366",
        });
        const cy = TOP_Y + ZONE_PAD_TOP + (topInnerH - CARD_H) / 2;
        svcCards.forEach((c, idx) => {
          positions[c.id] = { x: cursorX + ZONE_PAD_X + idx * (CARD_W + GAP_X), y: cy, w: CARD_W, h: CARD_H, card: c };
        });
        cursorX += zw;
      }
    }

    const topRowRightX = cursorX;

    // BOTTOM ROW (DATA LAYER + POST-PROCESSING / DOWNSTREAM)
    const ROW_GAP = 54;
    const BOT_Y = TOP_Y + topZoneH + ROW_GAP;
    const botZoneH = ZONE_PAD_TOP + CARD_H + ZONE_PAD_BOT;
    let botRightX = OUTER_X;

    const hasBottom = dataCards.length > 0 || downCards.length > 0;
    if (hasBottom) {
      let botX = appCards.length > 0 ? Math.max(OUTER_X, appStartX) : OUTER_X;
      if (dataCards.length > 0) {
        const zw = ZONE_PAD_X * 2 + dataCards.length * CARD_W + (dataCards.length - 1) * GAP_X;
        zoneBoxes.push({
          id: "data",
          label: zonesMeta.data || "DATA LAYER",
          x: botX,
          y: BOT_Y,
          w: zw,
          h: botZoneH,
          tint: boardLight ? "#f8fafc" : "#0f172a",
          border: boardLight ? "#cbd5e1" : "#1e293b",
        });
        dataCards.forEach((c, idx) => {
          positions[c.id] = {
            x: botX + ZONE_PAD_X + idx * (CARD_W + GAP_X),
            y: BOT_Y + ZONE_PAD_TOP,
            w: CARD_W,
            h: CARD_H,
            card: c,
          };
        });
        botX += zw + ZONE_GAP_X + 12;
        botRightX = Math.max(botRightX, botX);
      }

      if (downCards.length > 0) {
        const zw = ZONE_PAD_X * 2 + downCards.length * CARD_W + (downCards.length - 1) * GAP_X;
        // Align downstream cleanly under Services if space allows without colliding with Data Layer
        const preferredX = svcCards.length > 0 ? Math.max(botX, svcStartX - 30) : botX;
        zoneBoxes.push({
          id: "downstream",
          label: zonesMeta.downstream || "POST-PROCESSING & INTEGRATIONS",
          x: preferredX,
          y: BOT_Y,
          w: zw,
          h: botZoneH,
          tint: boardLight ? "#f0fdf4" : "#0a1f18",
          border: boardLight ? "#bbf7d0" : "#14532d",
        });
        downCards.forEach((c, idx) => {
          positions[c.id] = {
            x: preferredX + ZONE_PAD_X + idx * (CARD_W + GAP_X),
            y: BOT_Y + ZONE_PAD_TOP,
            w: CARD_W,
            h: CARD_H,
            card: c,
          };
        });
        botRightX = Math.max(botRightX, preferredX + zw);
      }
    }

    const hasWebhooks = edges.some((e) => e.kind === "webhook");
    const svgW = Math.max(920, topRowRightX + OUTER_X, botRightX + OUTER_X);
    const svgH = (hasBottom ? BOT_Y + botZoneH : TOP_Y + topZoneH) + (hasWebhooks ? 54 : 26);

    return {
      positions,
      zoneBoxes,
      svgW,
      svgH,
      gutterY: TOP_Y + topZoneH + ROW_GAP / 2,
      bottomTrackY: (hasBottom ? BOT_Y + botZoneH : TOP_Y + topZoneH) + 26,
    };
  }, [cards, edges, zonesMeta, boardLight]);

  const bgMain = boardLight ? "#ffffff" : "#0b1120";
  const textMain = boardLight ? "#0f172a" : "#f1f5f9";
  const textSub = boardLight ? "#475569" : "#94a3b8";
  const cardBg = boardLight ? "#ffffff" : "#111827";
  const cardBorder = boardLight ? "#e2e8f0" : "#1f2937";
  const pillBg = boardLight ? "#ffffff" : "#0f172a";

  // Precompute webhook index to stagger multiple webhook return tracks slightly
  let webhookIdx = 0;

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${layout.svgW} ${layout.svgH}`}
        className="w-full h-auto min-w-[820px] select-none"
        role="img"
        aria-label={flowBoard?.title || "System Architecture Diagram"}
      >
        <defs>
          <filter id="fb-shadow" x="-6%" y="-6%" width="112%" height="118%">
            <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#0f172a" floodOpacity={boardLight ? "0.08" : "0.35"} />
          </filter>
          <marker id="fb-arr-flow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#3b82f6" />
          </marker>
          <marker id="fb-arr-async" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#f59e0b" />
          </marker>
          <marker id="fb-arr-data" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#64748b" />
          </marker>
          <marker id="fb-arr-webhook" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#ea580c" />
          </marker>
        </defs>

        {/* Clean Canvas Surface */}
        <rect x={0} y={0} width={layout.svgW} height={layout.svgH} rx={14} fill={bgMain} />

        {/* Executive Board Header */}
        <g transform="translate(22, 18)">
          {/* Emblem bars (matches clean modern solution diagram header) */}
          <rect x={0} y={8} width={4} height={16} rx={2} fill="#38bdf8" />
          <rect x={6.5} y={3} width={4} height={26} rx={2} fill="#3b82f6" />
          <rect x={13} y={0} width={4} height={32} rx={2} fill="#4f46e5" />
          <rect x={19.5} y={6} width={4} height={20} rx={2} fill="#8b5cf6" />

          <text x={34} y={17} fill={textMain} fontSize="18" fontWeight="800" letterSpacing="-0.02em">
            {flowBoard?.title || "System Architecture"}
          </text>
          <text x={34} y={33} fill={textSub} fontSize="10.5" fontWeight="500">
            {(flowBoard?.subtitle || "").slice(0, 108)}
          </text>
        </g>

        {/* Top-Right Compact Legend Box */}
        <g transform={`translate(${layout.svgW - 228}, 12)`}>
          <rect
            x={0}
            y={0}
            width={206}
            height={52}
            rx={8}
            fill={boardLight ? "#f8fafc" : "#111827"}
            stroke={cardBorder}
            strokeWidth={1}
          />
          {/* Row 1: Request / Data Flow */}
          <line x1={12} y1={14} x2={34} y2={14} stroke="#3b82f6" strokeWidth={2} markerEnd="url(#fb-arr-flow)" />
          <text x={44} y={17.5} fill={textMain} fontSize="9.5" fontWeight="600">
            Request / Data Flow
          </text>
          {/* Row 2: Async / Webhook */}
          <line x1={12} y1={28} x2={34} y2={28} stroke="#ea580c" strokeWidth={1.8} strokeDasharray="4 3" markerEnd="url(#fb-arr-webhook)" />
          <text x={44} y={31.5} fill={textMain} fontSize="9.5" fontWeight="600">
            Async / Webhook
          </text>
          {/* Row 3: Data Store / Cache */}
          <line x1={12} y1={42} x2={34} y2={42} stroke="#64748b" strokeWidth={1.8} markerEnd="url(#fb-arr-data)" />
          <text x={44} y={45.5} fill={textMain} fontSize="9.5" fontWeight="600">
            Data Store / Cache
          </text>
        </g>

        {/* Architectural Zone Containers */}
        {layout.zoneBoxes.map((zb) => (
          <g key={zb.id}>
            <rect
              x={zb.x}
              y={zb.y}
              width={zb.w}
              height={zb.h}
              rx={12}
              fill={zb.tint}
              stroke={zb.border}
              strokeWidth={1.25}
            />
            <text
              x={zb.x + 14}
              y={zb.y + 18}
              fill={boardLight ? "#64748b" : "#94a3b8"}
              fontSize="9"
              fontWeight="800"
              letterSpacing="0.09em"
            >
              {zb.label}
            </text>
          </g>
        ))}

        {/* Clean Orthogonal & Smooth Connectors (rendered underneath cards for crisp joints, labels on top) */}
        {edges.map((edge, idx) => {
          const s = layout.positions[edge.source];
          const t = layout.positions[edge.target];
          if (!s || !t) return null;

          const kind = edge.kind || "flow";
          const color =
            kind === "async" ? "#f59e0b" : kind === "webhook" ? "#ea580c" : kind === "data" ? "#64748b" : "#3b82f6";
          const dash = kind === "async" || kind === "webhook" ? "5 4" : undefined;
          const marker = `url(#fb-arr-${kind === "async" || kind === "webhook" || kind === "data" ? kind : "flow"})`;

          let d = "";
          let lx = 0;
          let ly = 0;

          const sCx = s.x + s.w / 2;
          const sCy = s.y + s.h / 2;
          const tCx = t.x + t.w / 2;
          const tCy = t.y + t.h / 2;

          if (kind === "webhook") {
            // Route neatly along the bottom track so return callbacks never cross cards!
            const trackY = layout.bottomTrackY + webhookIdx * 12;
            webhookIdx += 1;
            const startX = sCx;
            const startY = s.y + s.h;
            const endX = tCx - 16;
            const endY = t.y + t.h;
            d = `M ${startX} ${startY} L ${startX} ${trackY} L ${endX} ${trackY} L ${endX} ${endY + 4}`;
            lx = (startX + endX) / 2;
            ly = trackY - 7;
          } else if (Math.abs(sCy - tCy) < 75 && s.x + s.w < t.x) {
            // Same row, left -> right
            const x1 = s.x + s.w;
            const x2 = t.x - 4;
            const mx = (x1 + x2) / 2;
            d = Math.abs(sCy - tCy) < 6 ? `M ${x1} ${sCy} L ${x2} ${tCy}` : `M ${x1} ${sCy} C ${mx} ${sCy}, ${mx} ${tCy}, ${x2} ${tCy}`;
            lx = mx;
            ly = (sCy + tCy) / 2 - 8;
          } else if (s.card.id === "svc_orchestrator" && t.x > s.x + s.w) {
            // Hub -> stacked right-side AI leaves (STT / LLM / TTS)
            const x1 = s.x + s.w;
            const x2 = t.x - 4;
            const mx = x1 + (x2 - x1) * 0.5;
            d = `M ${x1} ${sCy} C ${mx} ${sCy}, ${mx} ${tCy}, ${x2} ${tCy}`;
            lx = mx;
            ly = tCy - 8;
          } else if (s.y + s.h < t.y) {
            // Top Row -> Bottom Row (App -> Data Layer / Downstream) via middle gutter!
            const x1 = sCx;
            const y1 = s.y + s.h;
            const x2 = tCx;
            const y2 = t.y - 4;
            const gy = layout.gutterY + ((idx % 3) - 1) * 6;
            d = `M ${x1} ${y1} L ${x1} ${gy} L ${x2} ${gy} L ${x2} ${y2}`;
            lx = Math.abs(x1 - x2) < 40 ? x1 + 36 : (x1 + x2) / 2;
            ly = gy - 7;
          } else if (s.y > t.y + t.h) {
            // Bottom Row -> Top Row (e.g. Redis/Kafka -> Worker) via middle gutter!
            const x1 = sCx + 18;
            const y1 = s.y;
            const x2 = tCx + 18;
            const y2 = t.y + t.h + 4;
            const gy = layout.gutterY + 8;
            d = `M ${x1} ${y1} L ${x1} ${gy} L ${x2} ${gy} L ${x2} ${y2}`;
            lx = (x1 + x2) / 2;
            ly = gy + 11;
          } else {
            // Fallback smooth curve
            const x1 = s.x + s.w;
            const x2 = t.x - 4;
            const mx = (x1 + x2) / 2;
            d = `M ${x1} ${sCy} C ${mx} ${sCy}, ${mx} ${tCy}, ${x2} ${tCy}`;
            lx = mx;
            ly = (sCy + tCy) / 2 - 8;
          }

          const isHighlighted = highlightedIds.has(edge.source) || highlightedIds.has(edge.target) || selectedId === edge.source || selectedId === edge.target;
          const lblText = (edge.label || "").slice(0, 20);
          const pillW = Math.max(46, lblText.length * 5.2 + 12);

          return (
            <g key={`edge_${idx}`} opacity={selectedId || highlightedIds.size > 0 ? (isHighlighted ? 1 : 0.35) : 0.92}>
              <path
                d={d}
                fill="none"
                stroke={color}
                strokeWidth={isHighlighted ? 2.4 : 1.75}
                strokeDasharray={dash}
                markerEnd={marker}
              />
              {lblText && (
                <g transform={`translate(${lx - pillW / 2}, ${ly - 8})`}>
                  <rect x={0} y={0} width={pillW} height={15} rx={4} fill={pillBg} stroke={cardBorder} strokeWidth={0.8} />
                  <text x={pillW / 2} y={10.5} textAnchor="middle" fill={color} fontSize="8.2" fontWeight="700">
                    {lblText}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Crisp Component Cards */}
        {Object.values(layout.positions).map(({ x, y, w, h, card }) => {
          const pal = accentFor(card.accent);
          const isSel = selectedId === card.id;
          const isHi = highlightedIds.has(card.id);
          const isCompact = h <= 92;
          const headerH = isCompact ? 34 : 40;
          const bullets: string[] = (card.bullets || []).slice(0, isCompact ? 2 : 3);
          const clipId = `clip_${card.id}`;

          return (
            <g
              key={card.id}
              transform={`translate(${x}, ${y})`}
              onClick={() => onSelectCard(card)}
              className="cursor-pointer"
            >
              <defs>
                <clipPath id={clipId}>
                  <rect x={0} y={0} width={w} height={h} rx={10} />
                </clipPath>
              </defs>

              {/* Card Base */}
              <rect
                x={0}
                y={0}
                width={w}
                height={h}
                rx={10}
                fill={cardBg}
                stroke={isSel || isHi ? pal.header : cardBorder}
                strokeWidth={isSel || isHi ? 2.4 : 1.1}
                filter="url(#fb-shadow)"
              />

              {/* Solid Colored Header Band */}
              <g clipPath={`url(#${clipId})`}>
                <rect x={0} y={0} width={w} height={headerH} fill={pal.header} />
              </g>

              {/* Header Icon + Title + Tech Subtitle */}
              <CardSvgIcon icon={card.icon || "service"} x={10} y={isCompact ? 9 : 12} />
              <text
                x={30}
                y={isCompact ? 15 : 18}
                fill="#ffffff"
                fontSize={isCompact ? "10.5" : "11"}
                fontWeight="700"
              >
                {card.title.length > 19 ? `${card.title.slice(0, 18)}…` : card.title}
              </text>
              <text x={30} y={isCompact ? 27 : 31} fill="rgba(255,255,255,0.85)" fontSize="8.3" fontWeight="500">
                {(card.subtitle || "").length > 24 ? `${card.subtitle.slice(0, 23)}…` : card.subtitle}
              </text>

              {/* 2-3 Crisp Bullet Points */}
              {bullets.map((b, bIdx) => {
                const by = headerH + (isCompact ? 16 : 19) + bIdx * (isCompact ? 18 : 21);
                return (
                  <g key={bIdx}>
                    <circle cx={14} cy={by - 3} r={2.4} fill={pal.dot} />
                    <text x={23} y={by} fill={boardLight ? "#334155" : "#cbd5e1"} fontSize="9.2" fontWeight="500">
                      {b.length > 23 ? `${b.slice(0, 22)}…` : b}
                    </text>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function ArchitectureInfographic({
  systemModel,
  onOpenFile,
  onAskTutor,
  onSelectComponentId,
  variant = "full",
}: {
  systemModel: any;
  onOpenFile?: (filePath: string) => void;
  onAskTutor?: (prompt: string, actionType?: string) => void;
  onSelectComponentId?: (id: string) => void;
  variant?: "full" | "compact";
}) {
  const blueprint = systemModel?.architecture_blueprint;
  const flowBoard = blueprint?.flow_board;
  const simpleSteps: any[] = blueprint?.simple_steps || [];

  const [viewMode, setViewMode] = useState<ViewMode>("simple");
  const [boardLight, setBoardLight] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragOrigin = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const [fullScreen, setFullScreen] = useState(false);

  const [selectedNode, setSelectedNode] = useState<SelectedNodeInfo | null>(null);
  const [hoveredStepIdx, setHoveredStepIdx] = useState<number | null>(null);
  const [expandedStepIdx, setExpandedStepIdx] = useState<number | null>(null);
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({});

  if (!blueprint) {
    return systemModel?.architecture_mermaid ? (
      <MermaidDiagram chart={systemModel.architecture_mermaid} />
    ) : (
      <div className="rounded-xl border border-border bg-card p-6 text-center text-sm text-muted-foreground">
        Architecture blueprint is not available yet. Click <strong>Refresh System Model</strong> to generate it.
      </div>
    );
  }

  const toggleLayer = (key: string) => setCollapsed((prev) => ({ ...prev, [key]: !prev[key] }));
  const resetViewport = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const highlightedIds = useMemo(() => {
    const ids = new Set<string>();
    const activeStep = hoveredStepIdx !== null ? simpleSteps[hoveredStepIdx] : expandedStepIdx !== null ? simpleSteps[expandedStepIdx] : null;
    if (activeStep?.card_ids) {
      for (const cid of activeStep.card_ids) ids.add(cid);
    }
    return ids;
  }, [hoveredStepIdx, expandedStepIdx, simpleSteps]);

  const handleSelectFlowCard = (card: any) => {
    setSelectedNode({
      id: card.id,
      name: card.title,
      subtitle: card.subtitle,
      category: card.zone,
      description: card.what_it_does || card.subtitle,
      why_it_exists: card.why_it_exists,
      bullets: card.bullets || [],
      repository: card.repository,
      key_files: card.key_files || [],
      key_symbols: card.key_symbols || [],
    });
  };

  const handleSelectL2Component = (comp: any) => {
    onSelectComponentId?.(comp.id);
    setSelectedNode({
      id: comp.id,
      name: comp.name,
      subtitle: comp.layer,
      category: comp.layer,
      description: comp.what_it_does,
      why_it_exists: comp.why_it_exists,
      repository: comp.repository,
      directory: comp.directory,
      communicates_with: comp.communicates_with,
      data_handled: comp.data_handled,
      key_files: comp.key_files,
      key_symbols: comp.key_symbols,
    });
  };

  const l2Components: any[] = blueprint.layer_2_components || [];
  const l3Workflows: any[] = blueprint.layer_3_workflows || [];
  const l4Infra: any[] = blueprint.layer_4_infrastructure || [];
  const l5Impl: any[] = blueprint.layer_5_implementation || [];

  return (
    <div
      className={
        fullScreen
          ? "fixed inset-0 z-50 flex flex-col bg-background"
          : "rounded-xl border border-border bg-card overflow-hidden"
      }
    >
      {/* Clean Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-secondary/35 px-4 py-2.5">
        <div className="flex items-center gap-2 min-w-0">
          <Layers className="h-4 w-4 text-primary shrink-0" />
          <span className="font-semibold text-sm truncate">{flowBoard?.title || blueprint.project_name}</span>
          <Badge variant="outline" className="text-[10px] hidden sm:inline-flex">
            {blueprint.architecture_style}
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {/* Progressive Disclosure Switcher: Simple Flow (Default) -> Deep Dive -> Mermaid */}
          <div className="inline-flex rounded-lg border border-border bg-background p-0.5 text-[11px]">
            {(
              [
                { id: "simple", label: "Simple Flow" },
                { id: "deep", label: "Deep Dive" },
                ...(systemModel?.architecture_mermaid ? [{ id: "mermaid" as const, label: "Mermaid" }] : []),
              ] as const
            ).map((opt) => (
              <button
                key={opt.id}
                type="button"
                onClick={() => setViewMode(opt.id)}
                className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                  viewMode === opt.id
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {opt.label}
              </button>
            ))}
          </div>

          {viewMode === "simple" && (
            <button
              type="button"
              title={boardLight ? "Switch to dark canvas" : "Switch to light executive canvas"}
              onClick={() => setBoardLight((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-border bg-background px-2 py-1 text-[11px] text-muted-foreground hover:text-foreground"
            >
              {boardLight ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
            </button>
          )}

          {/* Zoom & Fit Controls */}
          <div className="inline-flex items-center rounded-lg border border-border bg-background p-0.5">
            <button
              type="button"
              title="Zoom out"
              onClick={() => setZoom((z) => Math.max(0.65, Number((z - 0.1).toFixed(2))))}
              className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <span className="px-1.5 font-mono text-[10px] text-muted-foreground">{Math.round(zoom * 100)}%</span>
            <button
              type="button"
              title="Zoom in"
              onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))}
              className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              title="Fit to screen"
              onClick={resetViewport}
              className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>

          <Button
            size="xs"
            variant="outline"
            onClick={() => {
              setFullScreen((v) => !v);
              resetViewport();
            }}
          >
            {fullScreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            {fullScreen ? "Exit" : "Full Screen"}
          </Button>
        </div>
      </div>

      {/* Main Content + On-Demand Slide-Over Inspector (Hidden Until Clicked!) */}
      <div className={`relative flex flex-1 min-h-0 ${fullScreen ? "overflow-hidden" : ""}`}>
        <div
          className={`flex-1 overflow-auto p-4 sm:p-5 ${zoom > 1 ? "cursor-grab active:cursor-grabbing" : ""}`}
          onMouseDown={(e) => {
            if (zoom <= 1) return;
            setDragging(true);
            dragOrigin.current = { x: e.clientX, y: e.clientY, px: pan.x, py: pan.y };
          }}
          onMouseMove={(e) => {
            if (!dragging || !dragOrigin.current) return;
            setPan({
              x: dragOrigin.current.px + (e.clientX - dragOrigin.current.x),
              y: dragOrigin.current.py + (e.clientY - dragOrigin.current.y),
            });
          }}
          onMouseUp={() => setDragging(false)}
          onMouseLeave={() => setDragging(false)}
        >
          {viewMode === "mermaid" && systemModel?.architecture_mermaid ? (
            <MermaidDiagram chart={systemModel.architecture_mermaid} />
          ) : (
            <div
              className="space-y-5 origin-top-left transition-transform duration-150"
              style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
            >
              {/* EXECUTIVE SOLUTION-ARCHITECTURE FLOW BOARD */}
              {flowBoard?.cards?.length > 0 && (
                <div className="rounded-xl border border-border shadow-sm overflow-hidden">
                  <SolutionFlowBoardSvg
                    flowBoard={flowBoard}
                    boardLight={boardLight}
                    selectedId={selectedNode?.id || null}
                    highlightedIds={highlightedIds}
                    onSelectCard={handleSelectFlowCard}
                  />
                </div>
              )}

              {/* ULTRA-SIMPLE STEP-BY-STEP EXPLANATION ("Until user asks more") */}
              {simpleSteps.length > 0 && (
                <section className="rounded-xl border border-border bg-background/80 p-4 sm:p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold tracking-tight">How It Works — Step by Step</h3>
                    <span className="text-[11px] text-muted-foreground">
                      Click any step or diagram box to go deeper
                    </span>
                  </div>

                  <ol className="space-y-2">
                    {simpleSteps.map((st, idx) => {
                      const isExpanded = expandedStepIdx === idx;
                      const isHovered = hoveredStepIdx === idx;
                      return (
                        <li
                          key={st.step || idx}
                          onMouseEnter={() => setHoveredStepIdx(idx)}
                          onMouseLeave={() => setHoveredStepIdx(null)}
                          className={`rounded-lg border transition-colors ${
                            isExpanded || isHovered
                              ? "border-primary/40 bg-primary/5"
                              : "border-transparent bg-secondary/30 hover:bg-secondary/50"
                          }`}
                        >
                          <button
                            type="button"
                            onClick={() => setExpandedStepIdx(isExpanded ? null : idx)}
                            className="flex w-full items-start gap-3 px-3.5 py-2.5 text-left"
                          >
                            <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/15 font-mono text-[11px] font-bold text-primary">
                              {st.step || idx + 1}
                            </span>
                            <span className="flex-1 text-sm font-medium leading-snug text-foreground">
                              {st.summary}
                            </span>
                            {isExpanded ? (
                              <ChevronDown className="h-4 w-4 text-muted-foreground shrink-0 mt-0.5" />
                            ) : (
                              <ChevronRight className="h-4 w-4 text-muted-foreground shrink-0 mt-0.5" />
                            )}
                          </button>

                          {/* Deeper explanation — strictly hidden until clicked! */}
                          {isExpanded && (
                            <div className="border-t border-border/60 px-11 pb-3 pt-2.5 space-y-2.5 text-xs text-muted-foreground">
                              <p className="leading-relaxed text-foreground/85">{st.detail}</p>
                              <div className="flex flex-wrap items-center gap-2">
                                {(st.key_files || []).slice(0, 3).map((fp: string) => (
                                  <button
                                    key={fp}
                                    type="button"
                                    onClick={() => onOpenFile?.(fp)}
                                    className="inline-flex items-center gap-1 rounded border border-border bg-card px-2 py-1 font-mono text-[11px] text-primary hover:bg-primary/10"
                                  >
                                    <Code2 className="h-3 w-3" /> {fp}
                                  </button>
                                ))}
                                {onAskTutor && (
                                  <button
                                    type="button"
                                    onClick={() =>
                                      onAskTutor(
                                        `Explain Step ${st.step || idx + 1} in deeper detail: "${st.summary}" — show how it works in code and what happens if it fails.`,
                                        "trace_flow"
                                      )
                                    }
                                    className="inline-flex items-center gap-1 rounded bg-primary/10 px-2.5 py-1 text-[11px] font-medium text-primary hover:bg-primary/20"
                                  >
                                    <Sparkles className="h-3 w-3" /> Ask Tutor for More
                                  </button>
                                )}
                              </div>
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ol>

                  {viewMode === "simple" && variant === "full" && (
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border/60 text-xs text-muted-foreground">
                      <span>Keeping it simple by default. Need component details, traced code flows, or file maps?</span>
                      <Button size="xs" variant="outline" onClick={() => setViewMode("deep")}>
                        Explore Deep Dive <ArrowRight className="h-3 w-3" />
                      </Button>
                    </div>
                  )}
                </section>
              )}

              {/* DEEP DIVE LAYERS (Strictly hidden until user switches to "Deep Dive"!) */}
              {viewMode === "deep" && (
                <>
                  {/* LAYER 2: COMPONENT RESPONSIBILITIES */}
                  {l2Components.length > 0 && (
                    <section className="rounded-xl border border-border bg-card/95 shadow-sm overflow-hidden">
                      <button
                        type="button"
                        onClick={() => toggleLayer("l2")}
                        className="flex w-full items-center justify-between border-b border-border bg-secondary/35 px-4 py-2.5 text-left"
                      >
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-blue-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-blue-600 dark:text-blue-400">
                            COMPONENTS
                          </span>
                          <span className="text-xs font-bold uppercase tracking-wide">
                            Component Responsibilities ({l2Components.length})
                          </span>
                        </div>
                        {collapsed.l2 ? <ChevronRight className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
                      </button>
                      {!collapsed.l2 && (
                        <div className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
                          {l2Components.map((comp: any) => (
                            <button
                              key={comp.id}
                              type="button"
                              onClick={() => handleSelectL2Component(comp)}
                              className={`rounded-xl border p-3.5 text-left transition-all ${
                                selectedNode?.id === comp.id
                                  ? "border-primary bg-primary/8 ring-1 ring-primary"
                                  : "border-border bg-background/70 hover:border-primary/50"
                              }`}
                            >
                              <div className="flex items-start justify-between gap-2">
                                <div className="flex items-center gap-2 min-w-0">
                                  <span className="rounded-lg bg-primary/10 p-1.5 text-primary shrink-0">
                                    <LayerIcon layer={comp.layer} className="h-3.5 w-3.5" />
                                  </span>
                                  <span className="font-semibold text-xs truncate">{comp.name}</span>
                                </div>
                                <Badge variant={comp.communication_mode === "async" ? "warning" : "outline"} className="text-[9px] shrink-0">
                                  {comp.communication_mode === "async" ? "Async" : "Sync"}
                                </Badge>
                              </div>
                              <p className="mt-2 text-[11px] text-muted-foreground line-clamp-2 leading-relaxed">
                                {comp.what_it_does}
                              </p>
                            </button>
                          ))}
                        </div>
                      )}
                    </section>
                  )}

                  {/* LAYER 3: TRACED END-TO-END WORKFLOWS */}
                  {l3Workflows.length > 0 && (
                    <section className="rounded-xl border border-border bg-card/95 shadow-sm overflow-hidden">
                      <button
                        type="button"
                        onClick={() => toggleLayer("l3")}
                        className="flex w-full items-center justify-between border-b border-border bg-secondary/35 px-4 py-2.5 text-left"
                      >
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-amber-600 dark:text-amber-400">
                            EXECUTION
                          </span>
                          <span className="text-xs font-bold uppercase tracking-wide">
                            Traced Code Workflows ({l3Workflows.length})
                          </span>
                        </div>
                        {collapsed.l3 ? <ChevronRight className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
                      </button>
                      {!collapsed.l3 && (
                        <div className="divide-y divide-border">
                          {l3Workflows.map((wf: any) => (
                            <div key={wf.id} className="p-4 space-y-2.5">
                              <div className="flex items-center gap-2">
                                <Workflow className="h-3.5 w-3.5 text-amber-500 shrink-0" />
                                <span className="font-semibold text-xs">{wf.name}</span>
                                <Badge variant="outline" className="text-[9px] uppercase">{wf.workflow_type}</Badge>
                              </div>
                              <div className="flex flex-wrap items-center gap-1.5">
                                {(wf.steps || []).map((st: any, idx: number) => (
                                  <React.Fragment key={`${wf.id}_${idx}`}>
                                    <button
                                      type="button"
                                      onClick={() => st.file_path && onOpenFile?.(st.file_path)}
                                      className="rounded-lg border border-border bg-secondary/40 px-2.5 py-1.5 text-left hover:border-primary"
                                    >
                                      <p className="font-mono text-[10px] font-semibold">{st.component}</p>
                                      <p className="text-[9px] text-muted-foreground">{st.action}</p>
                                    </button>
                                    {idx < wf.steps.length - 1 && <ArrowRight className="h-3.5 w-3.5 text-muted-foreground shrink-0" />}
                                  </React.Fragment>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </section>
                  )}

                  {/* LAYER 4: INFRASTRUCTURE & SUPPORTING SERVICES */}
                  {l4Infra.length > 0 && (
                    <section className="rounded-xl border border-border bg-card/95 shadow-sm overflow-hidden">
                      <button
                        type="button"
                        onClick={() => toggleLayer("l4")}
                        className="flex w-full items-center justify-between border-b border-border bg-secondary/35 px-4 py-2.5 text-left"
                      >
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-600 dark:text-emerald-400">
                            INFRASTRUCTURE
                          </span>
                          <span className="text-xs font-bold uppercase tracking-wide">
                            Supporting Services &amp; Stack
                          </span>
                        </div>
                        {collapsed.l4 ? <ChevronRight className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
                      </button>
                      {!collapsed.l4 && (
                        <div className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-3">
                          {l4Infra.map((grp: any) => (
                            <div key={grp.group} className="rounded-xl border border-border bg-background/70 p-3 space-y-2">
                              <div className="flex items-center gap-2 text-xs font-bold">
                                <InfraIcon group={grp.group} className="h-3.5 w-3.5 text-primary" />
                                <span>{grp.group}</span>
                              </div>
                              <div className="space-y-1.5">
                                {grp.items.map((it: any) => (
                                  <div key={it.name} className="rounded-lg border border-border/70 bg-secondary/30 px-2.5 py-1.5">
                                    <span className="text-[11px] font-semibold">{it.name}</span>
                                    {it.purpose && (
                                      <p className="text-[10px] text-muted-foreground mt-0.5 line-clamp-2">{it.purpose}</p>
                                    )}
                                  </div>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </section>
                  )}

                  {/* LAYER 5: IMPLEMENTATION MAPPING */}
                  {l5Impl.length > 0 && (
                    <section className="rounded-xl border border-border bg-card/95 shadow-sm overflow-hidden">
                      <button
                        type="button"
                        onClick={() => toggleLayer("l5")}
                        className="flex w-full items-center justify-between border-b border-border bg-secondary/35 px-4 py-2.5 text-left"
                      >
                        <div className="flex items-center gap-2">
                          <span className="rounded bg-violet-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-violet-600 dark:text-violet-400">
                            CODE MAP
                          </span>
                          <span className="text-xs font-bold uppercase tracking-wide">
                            Repository Implementation Mapping
                          </span>
                        </div>
                        {collapsed.l5 ? <ChevronRight className="h-4 w-4 text-muted-foreground" /> : <ChevronDown className="h-4 w-4 text-muted-foreground" />}
                      </button>
                      {!collapsed.l5 && (
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-xs">
                            <thead className="border-b border-border bg-secondary/30 text-[10px] uppercase text-muted-foreground">
                              <tr>
                                <th className="px-4 py-2">Component</th>
                                <th className="px-4 py-2">Directory</th>
                                <th className="px-4 py-2">Key Source Files</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-border">
                              {l5Impl.map((row: any) => (
                                <tr key={row.component_id} className="hover:bg-secondary/20">
                                  <td className="px-4 py-2.5 font-semibold">{row.component_name}</td>
                                  <td className="px-4 py-2.5 font-mono text-[11px] text-muted-foreground">{row.directory || "/"}</td>
                                  <td className="px-4 py-2.5">
                                    <div className="flex flex-wrap gap-1">
                                      {(row.key_files || []).slice(0, 3).map((fp: string) => (
                                        <button
                                          key={fp}
                                          type="button"
                                          onClick={() => onOpenFile?.(fp)}
                                          className="rounded border border-border bg-secondary/50 px-1.5 py-0.5 font-mono text-[10px] text-primary hover:bg-primary/10"
                                        >
                                          {fp.split("/").slice(-2).join("/")}
                                        </button>
                                      ))}
                                    </div>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </section>
                  )}
                </>
              )}
            </div>
          )}
        </div>

        {/* Interactive Component Inspector Slide-Over (Revealed ONLY when user clicks a card!) */}
        {selectedNode && (
          <aside className="w-full sm:w-80 lg:w-96 shrink-0 border-l border-border bg-card overflow-y-auto p-4 space-y-4 shadow-xl">
            <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
              <div className="min-w-0">
                <span className="text-[10px] font-bold uppercase tracking-wider text-primary">
                  {selectedNode.subtitle || selectedNode.category}
                </span>
                <h3 className="text-sm font-bold leading-snug mt-0.5">{selectedNode.name}</h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedNode(null)}
                className="rounded-lg p-1 text-muted-foreground hover:bg-secondary hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-2 text-xs">
              <p className="font-semibold text-muted-foreground uppercase text-[10px] tracking-wider">What it does</p>
              <p className="leading-relaxed text-foreground/90">{selectedNode.description}</p>
              {selectedNode.bullets && selectedNode.bullets.length > 0 && (
                <ul className="list-disc pl-4 space-y-1 text-foreground/85 pt-1">
                  {selectedNode.bullets.map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              )}
              {selectedNode.why_it_exists && (
                <p className="leading-relaxed text-muted-foreground pt-1">{selectedNode.why_it_exists}</p>
              )}
            </div>

            {selectedNode.key_files && selectedNode.key_files.length > 0 && (
              <div className="space-y-1.5 text-xs">
                <p className="font-semibold text-muted-foreground uppercase text-[10px] tracking-wider flex items-center gap-1">
                  <FolderTree className="h-3 w-3" /> Source Files
                </p>
                <div className="space-y-1">
                  {selectedNode.key_files.slice(0, 6).map((fp) => (
                    <button
                      key={fp}
                      type="button"
                      onClick={() => onOpenFile?.(fp)}
                      className="flex w-full items-center gap-1.5 rounded-lg border border-border bg-secondary/40 px-2.5 py-1.5 font-mono text-[11px] text-primary hover:bg-primary/10 text-left truncate"
                    >
                      <Code2 className="h-3 w-3 shrink-0" />
                      <span className="truncate">{fp}</span>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {onAskTutor && (
              <div className="pt-2 border-t border-border flex flex-wrap gap-2">
                <Button
                  size="xs"
                  variant="outline"
                  onClick={() =>
                    onAskTutor(
                      `Explain "${selectedNode.name}" in detail, how it connects to neighboring components, and show the actual code.`,
                      "trace_flow"
                    )
                  }
                >
                  <Sparkles className="h-3 w-3" /> Ask Tutor for More
                </Button>
                <Button
                  size="xs"
                  variant="ghost"
                  onClick={() =>
                    onAskTutor(`What happens if "${selectedNode.name}" fails or becomes unavailable?`, "what_if_fails")
                  }
                >
                  What if it fails?
                </Button>
              </div>
            )}
          </aside>
        )}
      </div>
    </div>
  );
}
