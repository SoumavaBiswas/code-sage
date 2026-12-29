"use client";

import React, { useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  Maximize2,
  Minimize2,
  Moon,
  Network,
  RotateCcw,
  Sparkles,
  Sun,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { MermaidDiagram } from "@/components/MermaidDiagram";

type ServiceViewMode = "flow" | "mermaid";

interface CleanServiceNode {
  id: string;
  name: string;
  subtitle: string;
  kind: string;
  zone: "edge" | "core" | "data" | "external";
  accent: string;
  icon: string;
  description: string;
  upstream: Array<{ service: string; mechanism: string; status: string }>;
  downstream: Array<{ service: string; mechanism: string; status: string }>;
  contract_change_impact: string;
  raw: any;
}

interface CleanEdge {
  source: string;
  target: string;
  label: string;
  kind: "sync" | "async" | "data" | "external";
  verified: boolean;
}

const ACCENTS: Record<string, { header: string; dot: string }> = {
  blue: { header: "#2563eb", dot: "#2563eb" },
  cyan: { header: "#0284c7", dot: "#06b6d4" },
  indigo: { header: "#4338ca", dot: "#4f46e5" },
  teal: { header: "#0d9488", dot: "#0d9488" },
  red: { header: "#dc2626", dot: "#ef4444" },
  amber: { header: "#d97706", dot: "#f59e0b" },
  purple: { header: "#6d28d9", dot: "#7c3aed" },
  orange: { header: "#ea580c", dot: "#f97316" },
  emerald: { header: "#16a34a", dot: "#22c55e" },
};

function ServiceGlyph({ icon, x, y }: { icon: string; x: number; y: number }) {
  return (
    <g transform={`translate(${x}, ${y})`} stroke="#ffffff" strokeWidth="1.6" fill="none" strokeLinecap="round" strokeLinejoin="round">
      {icon === "web" && (
        <>
          <rect x="1" y="2" width="12" height="10" rx="2" />
          <line x1="1" y1="5" x2="13" y2="5" />
        </>
      )}
      {icon === "proxy" && (
        <>
          <circle cx="7" cy="7" r="5.5" />
          <path d="M1.5 7h11M7 1.5c1.8 1.6 1.8 9.4 0 11M7 1.5c-1.8 1.6-1.8 9.4 0 11" />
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
      {icon === "worker" && <polygon points="8,1 3,8 7.5,8 6,13 11,6 6.5,6" fill="#ffffff" stroke="none" />}
      {icon === "db" && (
        <>
          <ellipse cx="7" cy="3" rx="5" ry="1.8" />
          <path d="M2 3v8c0 1 2.2 1.8 5 1.8s5-.8 5-1.8V3" />
          <path d="M2 7c0 1 2.2 1.8 5 1.8s5-.8 5-1.8" />
        </>
      )}
      {icon === "broker" && (
        <>
          <path d="M2 4l5-2.5L12 4 7 6.5 2 4z" />
          <path d="M2 7.5L7 10l5-2.5" />
          <path d="M2 10.5L7 13l5-2.5" />
        </>
      )}
      {icon === "cloud" && (
        <path d="M4 11h6.5a2.5 2.5 0 0 0 .4-4.96A3.8 3.8 0 0 0 3.5 5.4 2.8 2.8 0 0 0 4 11z" />
      )}
    </g>
  );
}

function prettyServiceName(raw: string): string {
  const low = raw.trim().toLowerCase();
  const known: Record<string, string> = {
    postgres: "PostgreSQL",
    postgresql: "PostgreSQL",
    redis: "Redis",
    neo4j: "Neo4j Graph DB",
    kafka: "Apache Kafka",
    "apache kafka": "Apache Kafka",
    s3: "Object Storage (S3)",
    minio: "MinIO / S3",
    "aws sdk": "Object Storage (S3)",
    nginx: "Nginx Gateway",
    api: "Backend API",
    backend: "Backend API",
    web: "Web Frontend",
    frontend: "Web Frontend",
    worker: "Background Worker",
    "celery-worker": "Celery Worker",
    "celery-beat": "Celery Beat",
    eval: "Evaluation Runner",
    langfuse: "Langfuse Tracing",
  };
  if (known[low]) return known[low];
  return raw
    .replace(/\bIntegration\b/gi, "")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .split(" ")
    .map((w) => (["stt", "tts", "llm", "api", "aws", "s3", "ai", "ui", "sdk"].includes(w.toLowerCase()) ? w.toUpperCase() : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(" ");
}

function shortMechanism(raw: string): string {
  const s = (raw || "").trim();
  const low = s.toLowerCase();
  if (low.includes("proxy_pass")) {
    const m = s.match(/proxy_pass\s+(\S+)/i);
    return m ? `HTTP ${m[1]}` : "HTTP Proxy";
  }
  if (low.includes("depends_on")) return "Depends on";
  if (low.includes("external api")) return "External API";
  if (low.includes("client sdk")) return "SDK / Driver";
  return s.length > 18 ? `${s.slice(0, 17)}…` : s;
}

function isMockOrFactoryStub(name: string): boolean {
  const low = name.toLowerCase();
  return /\b(mock|factory|stub|fake|dummy)\b/.test(low);
}

function ServiceDiscoveryBoardSvg({
  nodes,
  edges,
  boardLight,
  projectName,
  selectedId,
  hoveredId,
  onHover,
  onSelect,
}: {
  nodes: CleanServiceNode[];
  edges: CleanEdge[];
  boardLight: boolean;
  projectName: string;
  selectedId: string | null;
  hoveredId: string | null;
  onHover: (id: string | null) => void;
  onSelect: (node: CleanServiceNode) => void;
}) {
  const layout = useMemo(() => {
    const colSpecs = [
      { id: "edge" as const, label: "EDGE & FRONTEND", tintLight: "#f8fbff", tintDark: "#0f172a", borderLight: "#dbeafe", borderDark: "#1e3a5f" },
      { id: "core" as const, label: "SERVICES & WORKERS", tintLight: "#f8fafc", tintDark: "#111827", borderLight: "#e2e8f0", borderDark: "#1f2937" },
      { id: "data" as const, label: "DATASTORES & BROKERS", tintLight: "#f0fdf4", tintDark: "#0a1f18", borderLight: "#bbf7d0", borderDark: "#14532d" },
      { id: "external" as const, label: "EXTERNAL PROVIDERS", tintLight: "#faf8ff", tintDark: "#17112b", borderLight: "#e9d5ff", borderDark: "#3b2366" },
    ];

    const activeCols = colSpecs
      .map((spec) => ({ ...spec, items: nodes.filter((n) => n.zone === spec.id) }))
      .filter((c) => c.items.length > 0);

    const CARD_W = 192;
    const CARD_H = 88;
    const ROW_GAP = 16;
    const ZONE_PAD_X = 16;
    const ZONE_PAD_TOP = 30;
    const ZONE_PAD_BOT = 16;
    const COL_GAP = 72;
    const OUTER_X = 22;
    const TOP_Y = 76;

    const maxRows = Math.max(1, ...activeCols.map((c) => c.items.length));
    const innerH = maxRows * CARD_H + (maxRows - 1) * ROW_GAP;
    const zoneH = ZONE_PAD_TOP + innerH + ZONE_PAD_BOT;

    const positions: Record<string, { x: number; y: number; w: number; h: number; colIdx: number; node: CleanServiceNode }> = {};
    const zoneBoxes: Array<{ id: string; label: string; x: number; y: number; w: number; h: number; tint: string; border: string }> = [];

    let curX = OUTER_X;
    activeCols.forEach((col, colIdx) => {
      const zw = ZONE_PAD_X * 2 + CARD_W;
      zoneBoxes.push({
        id: col.id,
        label: col.label,
        x: curX,
        y: TOP_Y,
        w: zw,
        h: zoneH,
        tint: boardLight ? col.tintLight : col.tintDark,
        border: boardLight ? col.borderLight : col.borderDark,
      });

      const colH = col.items.length * CARD_H + (col.items.length - 1) * ROW_GAP;
      const startY = TOP_Y + ZONE_PAD_TOP + (innerH - colH) / 2;
      col.items.forEach((n, rIdx) => {
        positions[n.id] = {
          x: curX + ZONE_PAD_X,
          y: startY + rIdx * (CARD_H + ROW_GAP),
          w: CARD_W,
          h: CARD_H,
          colIdx,
          node: n,
        };
      });
      curX += zw + COL_GAP;
    });

    const svgW = Math.max(820, curX - COL_GAP + OUTER_X);
    const svgH = TOP_Y + zoneH + 26;
    return { positions, zoneBoxes, svgW, svgH };
  }, [nodes, boardLight]);

  const activeFocusId = hoveredId || selectedId;
  const connectedIds = useMemo(() => {
    const s = new Set<string>();
    if (!activeFocusId) return s;
    s.add(activeFocusId);
    for (const e of edges) {
      if (e.source === activeFocusId) s.add(e.target);
      if (e.target === activeFocusId) s.add(e.source);
    }
    return s;
  }, [activeFocusId, edges]);

  const bgMain = boardLight ? "#ffffff" : "#0b1120";
  const textMain = boardLight ? "#0f172a" : "#f1f5f9";
  const textSub = boardLight ? "#475569" : "#94a3b8";
  const cardBg = boardLight ? "#ffffff" : "#111827";
  const cardBorder = boardLight ? "#e2e8f0" : "#1f2937";
  const pillBg = boardLight ? "#ffffff" : "#0f172a";

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${layout.svgW} ${layout.svgH}`}
        className="w-full h-auto min-w-[760px] select-none"
        role="img"
        aria-label="Service Discovery Dependency Flow Board"
      >
        <defs>
          <filter id="sd-shadow" x="-6%" y="-6%" width="112%" height="118%">
            <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#0f172a" floodOpacity={boardLight ? "0.08" : "0.35"} />
          </filter>
          <marker id="sd-arr-sync" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#3b82f6" />
          </marker>
          <marker id="sd-arr-async" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#f59e0b" />
          </marker>
          <marker id="sd-arr-data" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#10b981" />
          </marker>
          <marker id="sd-arr-external" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#7c3aed" />
          </marker>
        </defs>

        <rect x={0} y={0} width={layout.svgW} height={layout.svgH} rx={14} fill={bgMain} />

        {/* Header */}
        <g transform="translate(22, 18)">
          <rect x={0} y={8} width={4} height={16} rx={2} fill="#38bdf8" />
          <rect x={6.5} y={3} width={4} height={26} rx={2} fill="#3b82f6" />
          <rect x={13} y={0} width={4} height={32} rx={2} fill="#4f46e5" />
          <rect x={19.5} y={6} width={4} height={20} rx={2} fill="#10b981" />
          <text x={34} y={17} fill={textMain} fontSize="17" fontWeight="800" letterSpacing="-0.02em">
            {projectName} — Service Discovery Map
          </text>
          <text x={34} y={33} fill={textSub} fontSize="10.5" fontWeight="500">
            Hover any service to highlight its exact dependencies · Click to inspect blast radius
          </text>
        </g>

        {/* Compact Top-Right Legend */}
        <g transform={`translate(${layout.svgW - 228}, 12)`}>
          <rect x={0} y={0} width={206} height={52} rx={8} fill={boardLight ? "#f8fafc" : "#111827"} stroke={cardBorder} strokeWidth={1} />
          <line x1={12} y1={14} x2={34} y2={14} stroke="#3b82f6" strokeWidth={2} markerEnd="url(#sd-arr-sync)" />
          <text x={44} y={17.5} fill={textMain} fontSize="9.5" fontWeight="600">Service / HTTP Call</text>
          <line x1={12} y1={28} x2={34} y2={28} stroke="#10b981" strokeWidth={2} markerEnd="url(#sd-arr-data)" />
          <text x={44} y={31.5} fill={textMain} fontSize="9.5" fontWeight="600">Datastore / Broker</text>
          <line x1={12} y1={42} x2={34} y2={42} stroke="#7c3aed" strokeWidth={1.8} strokeDasharray="4 3" markerEnd="url(#sd-arr-external)" />
          <text x={44} y={45.5} fill={textMain} fontSize="9.5" fontWeight="600">External / Inferred</text>
        </g>

        {/* Zone Containers */}
        {layout.zoneBoxes.map((zb) => (
          <g key={zb.id}>
            <rect x={zb.x} y={zb.y} width={zb.w} height={zb.h} rx={12} fill={zb.tint} stroke={zb.border} strokeWidth={1.25} />
            <text x={zb.x + 14} y={zb.y + 18} fill={boardLight ? "#64748b" : "#94a3b8"} fontSize="9" fontWeight="800" letterSpacing="0.09em">
              {zb.label}
            </text>
          </g>
        ))}

        {/* Connectors */}
        {edges.map((e, idx) => {
          const s = layout.positions[e.source];
          const t = layout.positions[e.target];
          if (!s || !t) return null;

          const isEdgeActive = !activeFocusId || e.source === activeFocusId || e.target === activeFocusId;
          const color =
            e.kind === "async" ? "#f59e0b" : e.kind === "data" ? "#10b981" : e.kind === "external" ? "#7c3aed" : "#3b82f6";
          const dash = !e.verified || e.kind === "async" || e.kind === "external" ? "5 4" : undefined;
          const marker = `url(#sd-arr-${e.kind})`;

          let d = "";
          let lx = 0;
          let ly = 0;

          if (s.colIdx === t.colIdx) {
            // Same column vertical arc on left margin of card
            const x1 = s.x + s.w;
            const y1 = s.y + s.h / 2;
            const x2 = t.x + t.w;
            const y2 = t.y + t.h / 2;
            const bulge = x1 + 26;
            d = `M ${x1} ${y1} C ${bulge} ${y1}, ${bulge} ${y2}, ${x2 + 2} ${y2}`;
            lx = bulge + 8;
            ly = (y1 + y2) / 2;
          } else {
            const forward = s.x < t.x;
            const x1 = forward ? s.x + s.w : s.x;
            const y1 = s.y + s.h / 2;
            const x2 = forward ? t.x - 4 : t.x + t.w + 4;
            const y2 = t.y + t.h / 2;
            const span = Math.abs(x2 - x1);
            const cOffset = Math.min(span * 0.45, 72);
            const cx1 = forward ? x1 + cOffset : x1 - cOffset;
            const cx2 = forward ? x2 - cOffset : x2 + cOffset;
            d = `M ${x1} ${y1} C ${cx1} ${y1}, ${cx2} ${y2}, ${x2} ${y2}`;
            lx = (x1 + x2) / 2;
            ly = (y1 + y2) / 2 - 6;
          }

          // Only show edge pills on focused edges (or when total edges <= 10) to avoid label pileups!
          const showLabel = e.label && (activeFocusId ? isEdgeActive : edges.length <= 10);
          const pillW = Math.max(46, e.label.length * 5.2 + 12);

          return (
            <g key={`sd_edge_${idx}`} opacity={isEdgeActive ? (activeFocusId ? 1 : 0.8) : 0.14}>
              <path
                d={d}
                fill="none"
                stroke={color}
                strokeWidth={activeFocusId && isEdgeActive ? 2.4 : 1.65}
                strokeDasharray={dash}
                markerEnd={marker}
              />
              {showLabel && (
                <g transform={`translate(${lx - pillW / 2}, ${ly - 7})`}>
                  <rect x={0} y={0} width={pillW} height={14} rx={4} fill={pillBg} stroke={cardBorder} strokeWidth={0.8} />
                  <text x={pillW / 2} y={10} textAnchor="middle" fill={color} fontSize="8" fontWeight="700">
                    {e.label}
                  </text>
                </g>
              )}
            </g>
          );
        })}

        {/* Service Cards */}
        {Object.values(layout.positions).map(({ x, y, w, h, node }) => {
          const pal = ACCENTS[node.accent] || ACCENTS.indigo;
          const isSel = selectedId === node.id;
          const isRelated = !activeFocusId || connectedIds.has(node.id);
          const clipId = `sd_clip_${node.id.replace(/[^A-Za-z0-9_]/g, "_")}`;

          return (
            <g
              key={node.id}
              transform={`translate(${x}, ${y})`}
              opacity={isRelated ? 1 : 0.35}
              onMouseEnter={() => onHover(node.id)}
              onMouseLeave={() => onHover(null)}
              onClick={() => onSelect(node)}
              className="cursor-pointer"
            >
              <defs>
                <clipPath id={clipId}>
                  <rect x={0} y={0} width={w} height={h} rx={10} />
                </clipPath>
              </defs>

              <rect
                x={0}
                y={0}
                width={w}
                height={h}
                rx={10}
                fill={cardBg}
                stroke={isSel ? pal.header : cardBorder}
                strokeWidth={isSel ? 2.4 : 1.1}
                filter="url(#sd-shadow)"
              />

              <g clipPath={`url(#${clipId})`}>
                <rect x={0} y={0} width={w} height={36} fill={pal.header} />
              </g>

              <ServiceGlyph icon={node.icon} x={10} y={11} />
              <text x={30} y={16.5} fill="#ffffff" fontSize="11" fontWeight="700">
                {node.name.length > 21 ? `${node.name.slice(0, 20)}…` : node.name}
              </text>
              <text x={30} y={29} fill="rgba(255,255,255,0.85)" fontSize="8.3" fontWeight="500">
                {node.subtitle}
              </text>

              {/* Concise 2-line body */}
              <circle cx={14} cy={51} r={2.3} fill={pal.dot} />
              <text x={23} y={54} fill={boardLight ? "#334155" : "#cbd5e1"} fontSize="9.2" fontWeight="500">
                {node.upstream.length} upstream · {node.downstream.length} downstream
              </text>

              <circle cx={14} cy={70} r={2.3} fill={pal.dot} />
              <text x={23} y={73} fill={boardLight ? "#64748b" : "#94a3b8"} fontSize="8.8" fontWeight="500">
                {(node.description || node.subtitle).length > 26
                  ? `${(node.description || node.subtitle).slice(0, 25)}…`
                  : node.description || node.subtitle}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function ServiceMapView({
  systemModel,
  onAskTutor,
}: {
  systemModel: any;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const serviceMap = systemModel?.service_map || { services: [], edges: [], mermaid: null };
  const orgTopo = systemModel?.organization_topology || null;
  const rawServices: any[] = serviceMap.services || [];
  const rawEdges: any[] = serviceMap.edges || [];

  const [viewMode, setViewMode] = useState<ServiceViewMode>("flow");
  const [boardLight, setBoardLight] = useState(true);
  const [showMocks, setShowMocks] = useState(false);
  const [showAllCards, setShowAllCards] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragOrigin = useRef<{ x: number; y: number; px: number; py: number } | null>(null);
  const [fullScreen, setFullScreen] = useState(false);

  const resetViewport = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  // Deduplicate aliases (e.g. kafka + Apache Kafka, s3 + AWS SDK) & hide test mocks unless toggled
  const { cleanNodes, cleanEdges, mockCount } = useMemo(() => {
    let mocks = 0;
    const idRemap: Record<string, string> = {};
    const nodeByCanonical: Record<string, CleanServiceNode> = {};

    const classifyNode = (svc: any): Omit<CleanServiceNode, "id" | "upstream" | "downstream"> => {
      const name = prettyServiceName(String(svc.name || svc.id));
      const low = `${svc.id} ${svc.name}`.toLowerCase();
      const kind = String(svc.kind || "service").toLowerCase();

      if (kind === "proxy" || /\b(nginx|gateway|traefik|envoy)\b/.test(low)) {
        return { name, subtitle: "Reverse Proxy / Edge", kind, zone: "edge", accent: "cyan", icon: "proxy", description: svc.description || "Routes external traffic", contract_change_impact: svc.contract_change_impact || "", raw: svc };
      }
      if (/\b(web|frontend|portal|storefront|ui|client)\b/.test(low)) {
        return { name, subtitle: "Web Application", kind: "frontend", zone: "edge", accent: "blue", icon: "web", description: svc.description || "User interface client", contract_change_impact: svc.contract_change_impact || "", raw: svc };
      }
      if (kind === "broker" || /\b(kafka|redis|rabbit|nats|sqs)\b/.test(low)) {
        const isRedis = low.includes("redis");
        return { name, subtitle: isRedis ? "Cache & Task Broker" : "Event Broker", kind: "broker", zone: "data", accent: "red", icon: "broker", description: svc.description || "Async messaging & caching", contract_change_impact: svc.contract_change_impact || "", raw: svc };
      }
      if (kind === "datastore" || /\b(postgres|mysql|mongo|neo4j|sqlite|s3|minio|aws sdk|storage|qdrant|pinecone)\b/.test(low)) {
        const isStorage = /\b(s3|minio|aws sdk|storage)\b/.test(low);
        return { name, subtitle: isStorage ? "Object Storage" : "Primary Datastore", kind: "datastore", zone: "data", accent: isStorage ? "amber" : "blue", icon: "db", description: svc.description || "Persistent data store", contract_change_impact: svc.contract_change_impact || "", raw: svc };
      }
      if (kind === "external_provider") {
        const isTel = /\b(exotel|twilio|plivo)\b/.test(low);
        const isMsg = /\b(gupshup|whatsapp|slack|sendgrid)\b/.test(low);
        return { name, subtitle: isTel ? "Telephony Provider" : isMsg ? "Messaging Provider" : "External API / AI", kind, zone: "external", accent: isTel ? "orange" : isMsg ? "emerald" : "purple", icon: "cloud", description: svc.description || "Third-party integration", contract_change_impact: svc.contract_change_impact || "", raw: svc };
      }
      const isWorker = /\b(worker|beat|consumer|scheduler|eval)\b/.test(low);
      return { name, subtitle: isWorker ? "Async Worker" : "Application Service", kind, zone: "core", accent: isWorker ? "teal" : "indigo", icon: isWorker ? "worker" : "api", description: svc.description || "Core runtime service", contract_change_impact: svc.contract_change_impact || "", raw: svc };
    };

    for (const svc of rawServices) {
      const rawName = String(svc.name || svc.id);
      if (!showMocks && isMockOrFactoryStub(rawName)) {
        mocks += 1;
        continue;
      }
      const meta = classifyNode(svc);
      const canonicalId = meta.name.toLowerCase().replace(/[^a-z0-9]+/g, "_");
      idRemap[String(svc.id)] = canonicalId;
      if (!nodeByCanonical[canonicalId]) {
        nodeByCanonical[canonicalId] = {
          id: canonicalId,
          ...meta,
          upstream: [],
          downstream: [],
        };
      }
    }

    const edgeSet = new Set<string>();
    const outEdges: CleanEdge[] = [];
    for (const e of rawEdges) {
      const src = idRemap[String(e.source)];
      const dst = idRemap[String(e.target)];
      if (!src || !dst || src === dst) continue;
      const key = `${src}->${dst}`;
      if (edgeSet.has(key)) continue;
      edgeSet.add(key);

      const dstNode = nodeByCanonical[dst];
      const mech = shortMechanism(String(e.mechanism || ""));
      const kind: CleanEdge["kind"] =
        dstNode.zone === "external"
          ? "external"
          : dstNode.kind === "broker"
          ? "async"
          : dstNode.zone === "data"
          ? "data"
          : "sync";
      const verified = String(e.confidence_status || "verified") === "verified";
      outEdges.push({ source: src, target: dst, label: mech, kind, verified });

      nodeByCanonical[src].upstream.push({ service: dstNode.name, mechanism: mech, status: verified ? "verified" : "inferred" });
      dstNode.downstream.push({ service: nodeByCanonical[src].name, mechanism: mech, status: verified ? "verified" : "inferred" });
    }

    return {
      cleanNodes: Object.values(nodeByCanonical),
      cleanEdges: outEdges,
      mockCount: mocks,
    };
  }, [rawServices, rawEdges, showMocks]);

  const selectedNode = useMemo(
    () => cleanNodes.find((n) => n.id === selectedId) || null,
    [cleanNodes, selectedId]
  );

  // Concise plain-English 3-4 line dependency summary ("until user asks more")
  const quickSummaryLines = useMemo(() => {
    const edgeNames = cleanNodes.filter((n) => n.zone === "edge").map((n) => n.name);
    const coreNames = cleanNodes.filter((n) => n.zone === "core").map((n) => n.name);
    const dataNames = cleanNodes.filter((n) => n.zone === "data").map((n) => n.name);
    const extNames = cleanNodes.filter((n) => n.zone === "external").map((n) => n.name);

    const lines: string[] = [];
    if (edgeNames.length && coreNames.length) {
      lines.push(`Traffic enters via ${edgeNames.join(" & ")} and routes to ${coreNames[0]}.`);
    }
    if (coreNames.length > 1) {
      lines.push(`Core runtime splits work across ${coreNames.join(", ")}.`);
    }
    if (dataNames.length) {
      lines.push(`Persistent state and async queues run on ${dataNames.join(", ")}.`);
    }
    if (extNames.length) {
      lines.push(`External capabilities connect to ${extNames.slice(0, 5).join(", ")}${extNames.length > 5 ? ` (+${extNames.length - 5} more)` : ""}.`);
    }
    return lines;
  }, [cleanNodes]);

  const projectName = systemModel?.architecture_blueprint?.project_name || "Project";

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {orgTopo?.is_multi_repo && orgTopo.tiers?.length > 0 && (
        <Card className="p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold">
                Organizational Topology ({orgTopo.repository_count} Repositories)
              </h2>
              <p className="text-xs text-muted-foreground">
                Repositories grouped by architectural tier with fan-in/fan-out coupling and shared library hubs.
              </p>
            </div>
            {orgTopo.shared_libraries?.length > 0 && (
              <Badge variant="default">{orgTopo.shared_libraries.length} Shared Hub(s)</Badge>
            )}
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            {orgTopo.tiers.map((tier: any) => (
              <div key={tier.tier} className="rounded-lg border border-border bg-background/60 p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-xs font-semibold">{tier.tier}</p>
                  <Badge variant="secondary" className="text-[10px]">{tier.count}</Badge>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {(tier.repositories || []).slice(0, 8).map((r: any) => (
                    <span key={r.name} className="rounded border border-border bg-card px-2 py-0.5 text-[11px] font-mono">
                      {r.name}
                      {r.fan_in > 0 ? ` (←${r.fan_in})` : ""}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Executive Service Discovery Flow Board */}
      <div
        className={
          fullScreen
            ? "fixed inset-0 z-50 flex flex-col bg-background"
            : "rounded-xl border border-border bg-card overflow-hidden"
        }
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-secondary/35 px-4 py-2.5">
          <div className="flex items-center gap-2 min-w-0">
            <Network className="h-4 w-4 text-primary shrink-0" />
            <span className="font-semibold text-sm truncate">Service Discovery &amp; Dependency Map</span>
            <Badge variant="success" className="text-[10px] hidden sm:inline-flex">
              {cleanEdges.filter((e) => e.verified).length} Verified
            </Badge>
            {cleanEdges.some((e) => !e.verified) && (
              <Badge variant="warning" className="text-[10px] hidden sm:inline-flex">
                {cleanEdges.filter((e) => !e.verified).length} Inferred
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {mockCount > 0 && (
              <button
                type="button"
                onClick={() => setShowMocks((v) => !v)}
                className="rounded-lg border border-border bg-background px-2 py-1 text-[11px] text-muted-foreground hover:text-foreground"
              >
                {showMocks ? "Hide" : "Show"} {mockCount} mock(s)
              </button>
            )}

            <div className="inline-flex rounded-lg border border-border bg-background p-0.5 text-[11px]">
              {(
                [
                  { id: "flow", label: "Flow Board" },
                  ...(serviceMap.mermaid ? [{ id: "mermaid" as const, label: "Mermaid" }] : []),
                ] as const
              ).map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setViewMode(opt.id)}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    viewMode === opt.id ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            {viewMode === "flow" && (
              <button
                type="button"
                title={boardLight ? "Switch to dark canvas" : "Switch to light executive canvas"}
                onClick={() => setBoardLight((v) => !v)}
                className="rounded-lg border border-border bg-background px-2 py-1 text-[11px] text-muted-foreground hover:text-foreground"
              >
                {boardLight ? <Moon className="h-3.5 w-3.5" /> : <Sun className="h-3.5 w-3.5" />}
              </button>
            )}

            <div className="inline-flex items-center rounded-lg border border-border bg-background p-0.5">
              <button type="button" onClick={() => setZoom((z) => Math.max(0.65, Number((z - 0.1).toFixed(2))))} className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground">
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
              <span className="px-1.5 font-mono text-[10px] text-muted-foreground">{Math.round(zoom * 100)}%</span>
              <button type="button" onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))} className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground">
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
              <button type="button" onClick={resetViewport} className="rounded p-1 text-muted-foreground hover:bg-secondary hover:text-foreground">
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            </div>

            <Button size="xs" variant="outline" onClick={() => { setFullScreen((v) => !v); resetViewport(); }}>
              {fullScreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              {fullScreen ? "Exit" : "Full Screen"}
            </Button>
          </div>
        </div>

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
            {viewMode === "mermaid" && serviceMap.mermaid ? (
              <MermaidDiagram chart={serviceMap.mermaid} />
            ) : cleanNodes.length > 0 ? (
              <div
                className="space-y-4 origin-top-left transition-transform duration-150"
                style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
              >
                <div className="rounded-xl border border-border shadow-sm overflow-hidden">
                  <ServiceDiscoveryBoardSvg
                    nodes={cleanNodes}
                    edges={cleanEdges}
                    boardLight={boardLight}
                    projectName={projectName}
                    selectedId={selectedId}
                    hoveredId={hoveredId}
                    onHover={setHoveredId}
                    onSelect={(node) => setSelectedId(node.id === selectedId ? null : node.id)}
                  />
                </div>

                {/* Simple Plain-English Summary ("Until user asks more") */}
                {quickSummaryLines.length > 0 && (
                  <div className="rounded-xl border border-border bg-background/80 p-4 space-y-2">
                    <h3 className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      How Services Connect (Quick Summary)
                    </h3>
                    <ol className="space-y-1.5 text-sm">
                      {quickSummaryLines.map((line, i) => (
                        <li key={i} className="flex items-start gap-2.5">
                          <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary/15 font-mono text-[11px] font-bold text-primary">
                            {i + 1}
                          </span>
                          <span className="text-foreground/90 leading-snug">{line}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-muted-foreground text-center py-8">
                Single-service application with no separate runtime service nodes detected.
              </p>
            )}
          </div>

          {/* Click-to-Inspect Service Slide-Over Drawer */}
          {selectedNode && (
            <aside className="w-full sm:w-80 lg:w-96 shrink-0 border-l border-border bg-card overflow-y-auto p-4 space-y-4 shadow-xl">
              <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
                <div>
                  <span className="text-[10px] font-bold uppercase tracking-wider text-primary">
                    {selectedNode.subtitle}
                  </span>
                  <h3 className="text-sm font-bold mt-0.5">{selectedNode.name}</h3>
                </div>
                <button type="button" onClick={() => setSelectedId(null)} className="rounded-lg p-1 text-muted-foreground hover:bg-secondary">
                  <X className="h-4 w-4" />
                </button>
              </div>

              <p className="text-xs text-foreground/90 leading-relaxed">{selectedNode.description}</p>

              <div className="space-y-2 text-xs">
                <p className="font-semibold flex items-center gap-1 text-foreground">
                  <ArrowUpRight className="h-3.5 w-3.5 text-primary" />
                  Depends On ({selectedNode.upstream.length})
                </p>
                {selectedNode.upstream.length > 0 ? (
                  <ul className="space-y-1">
                    {selectedNode.upstream.map((u, idx) => (
                      <li key={idx} className="flex items-center justify-between rounded-md bg-secondary/40 px-2.5 py-1.5">
                        <span className="font-medium truncate">{u.service}</span>
                        <span className="text-[10px] text-muted-foreground shrink-0">{u.mechanism}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted-foreground">No upstream dependencies.</p>
                )}
              </div>

              <div className="space-y-2 text-xs">
                <p className="font-semibold flex items-center gap-1 text-foreground">
                  <ArrowDownLeft className="h-3.5 w-3.5 text-emerald-500" />
                  Used By ({selectedNode.downstream.length})
                </p>
                {selectedNode.downstream.length > 0 ? (
                  <ul className="space-y-1">
                    {selectedNode.downstream.map((d, idx) => (
                      <li key={idx} className="flex items-center justify-between rounded-md bg-secondary/40 px-2.5 py-1.5">
                        <span className="font-medium truncate">{d.service}</span>
                        <span className="text-[10px] text-muted-foreground shrink-0">{d.mechanism}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-muted-foreground">Entry point / top-level caller.</p>
                )}
              </div>

              {selectedNode.contract_change_impact && (
                <div className="rounded-lg border border-border bg-secondary/30 p-3 text-[11px] text-muted-foreground">
                  <strong className="text-foreground">Blast radius:</strong> {selectedNode.contract_change_impact}
                </div>
              )}

              <Button
                size="xs"
                variant="outline"
                className="w-full"
                onClick={() =>
                  onAskTutor(
                    `What happens if "${selectedNode.name}" becomes slow or unavailable, and which services are affected?`,
                    "what_if_fails"
                  )
                }
              >
                <Sparkles className="h-3.5 w-3.5" /> Ask Tutor: Failure Impact
              </Button>
            </aside>
          )}
        </div>
      </div>

      {/* Collapsible Full Service Cards List (Hidden until user clicks for more) */}
      {cleanNodes.length > 0 && (
        <div className="space-y-3">
          <div className="flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3">
            <span className="text-xs text-muted-foreground">
              <strong className="text-foreground">All Service Contracts &amp; Blast Radius</strong> ({cleanNodes.length} services)
            </span>
            <Button size="xs" variant="outline" onClick={() => setShowAllCards((v) => !v)}>
              {showAllCards ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              {showAllCards ? "Hide Service Cards" : `Inspect All ${cleanNodes.length} Services`}
            </Button>
          </div>

          {showAllCards && (
            <div className="grid gap-4 md:grid-cols-2">
              {cleanNodes.map((svc) => (
                <Card key={svc.id} className="p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <h3 className="font-semibold text-sm">{svc.name}</h3>
                        <Badge variant="secondary" className="text-[10px]">{svc.subtitle}</Badge>
                      </div>
                      <p className="mt-1 text-xs text-muted-foreground">{svc.description}</p>
                    </div>
                    <Button
                      size="xs"
                      variant="ghost"
                      onClick={() =>
                        onAskTutor(
                          `What happens if "${svc.name}" becomes slow or unavailable, and which downstream services are affected?`,
                          "what_if_fails"
                        )
                      }
                    >
                      <Sparkles className="h-3 w-3" /> Failure Impact
                    </Button>
                  </div>
                  <div className="grid gap-2.5 sm:grid-cols-2 text-xs">
                    <div className="rounded-lg border border-border bg-background/60 p-2.5 space-y-1">
                      <p className="font-semibold text-[11px]">Depends On ({svc.upstream.length})</p>
                      {svc.upstream.length > 0 ? (
                        svc.upstream.map((u, i) => (
                          <p key={i} className="text-[11px] text-muted-foreground truncate">→ {u.service}</p>
                        ))
                      ) : (
                        <p className="text-[11px] text-muted-foreground">None</p>
                      )}
                    </div>
                    <div className="rounded-lg border border-border bg-background/60 p-2.5 space-y-1">
                      <p className="font-semibold text-[11px]">Used By ({svc.downstream.length})</p>
                      {svc.downstream.length > 0 ? (
                        svc.downstream.map((d, i) => (
                          <p key={i} className="text-[11px] text-muted-foreground truncate">← {d.service}</p>
                        ))
                      ) : (
                        <p className="text-[11px] text-muted-foreground">Entry / leaf</p>
                      )}
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
