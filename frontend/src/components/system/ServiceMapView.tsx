"use client";

import React, { useMemo, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  Cloud,
  Database,
  Maximize2,
  Minimize2,
  Moon,
  Network,
  RotateCcw,
  Server,
  Sparkles,
  Sun,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { Badge, Button, Card } from "@/components/ui/primitives";
import { MermaidDiagram } from "@/components/MermaidDiagram";

type ServiceViewMode = "flow" | "mermaid";

interface ServiceCommNode {
  id: string;
  name: string;
  subtitle: string;
  zone: "edge" | "core" | "data" | "external";
  category: string;
  boundary_category?: "deployed_service" | "background_worker" | "application_module" | "internal_component" | "infrastructure_service" | "external_system";
  boundary_label?: string;
  parent_deployed_service?: string | null;
  deployment_evidence?: string;
  accent: string;
  icon: string;
  description: string;
  key_files?: string[];
  talks_to_services: string[];
  talks_to_datastores: string[];
  talks_to_external: string[];
  called_by: string[];
}

const BOUNDARY_BADGE_STYLES: Record<string, string> = {
  deployed_service: "border-blue-500/35 bg-blue-500/10 text-blue-700 dark:text-blue-300",
  background_worker: "border-teal-500/35 bg-teal-500/10 text-teal-700 dark:text-teal-300",
  application_module: "border-indigo-500/35 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300",
  internal_component: "border-slate-500/35 bg-slate-500/10 text-slate-700 dark:text-slate-300",
  infrastructure_service: "border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
  external_system: "border-violet-500/35 bg-violet-500/10 text-violet-700 dark:text-violet-300",
};

interface ServiceCommEdge {
  source: string;
  target: string;
  label: string;
  target_type: "service" | "datastore" | "external";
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

function compactList(items: string[], maxChars = 22): string {
  if (!items.length) return "";
  const short = items.map((s) => s.replace(/\s+(Service|API|Graph DB|Telephony)$/i, "").replace("Object Storage (S3)", "S3"));
  let out = short[0];
  for (let i = 1; i < short.length; i++) {
    const next = `${out}, ${short[i]}`;
    if (next.length > maxChars) {
      return `${out} +${short.length - i}`;
    }
    out = next;
  }
  return out;
}

function ServiceDiscoveryBoardSvg({
  nodes,
  edges,
  deploymentBoundaries,
  boardLight,
  projectName,
  selectedId,
  hoveredId,
  onHover,
  onSelect,
}: {
  nodes: ServiceCommNode[];
  edges: ServiceCommEdge[];
  deploymentBoundaries?: any;
  boardLight: boolean;
  projectName: string;
  selectedId: string | null;
  hoveredId: string | null;
  onHover: (id: string | null) => void;
  onSelect: (node: ServiceCommNode) => void;
}) {
  const layout = useMemo(() => {
    const edgeNodes = nodes.filter((n) => n.zone === "edge");
    const coreNodes = nodes.filter((n) => n.zone === "core");
    const dataNodes = nodes.filter((n) => n.zone === "data");
    const extNodes = nodes.filter((n) => n.zone === "external");

    // If > 5 individual services, arrange them neatly in a 2-column sub-grid inside INDIVIDUAL SERVICES so the diagram stays compact!
    const coreCols = coreNodes.length > 5 ? 2 : 1;
    const coreRows = Math.ceil(coreNodes.length / coreCols);

    const CARD_W = 196;
    const CORE_H = 104;
    const SIDE_H = 82;
    const GAP_X = 24;
    const GAP_Y = 14;
    const ZONE_PAD_X = 16;
    const ZONE_PAD_TOP = 30;
    const ZONE_PAD_BOT = 16;
    const COL_GAP = 64;
    const OUTER_X = 22;
    const TOP_Y = 76;

    const colHeights = [
      edgeNodes.length ? edgeNodes.length * SIDE_H + (edgeNodes.length - 1) * GAP_Y : 0,
      coreNodes.length ? coreRows * CORE_H + (coreRows - 1) * GAP_Y : 0,
      dataNodes.length ? dataNodes.length * SIDE_H + (dataNodes.length - 1) * GAP_Y : 0,
      extNodes.length ? extNodes.length * SIDE_H + (extNodes.length - 1) * GAP_Y : 0,
    ];
    const innerH = Math.max(220, ...colHeights);
    const zoneH = ZONE_PAD_TOP + innerH + ZONE_PAD_BOT;

    const positions: Record<string, { x: number; y: number; w: number; h: number; zone: string; node: ServiceCommNode }> = {};
    const zoneBoxes: Array<{ id: string; label: string; x: number; y: number; w: number; h: number; tint: string; border: string }> = [];

    let curX = OUTER_X;

    const placeColumn = (
      id: string,
      label: string,
      items: ServiceCommNode[],
      cardH: number,
      tintLight: string,
      tintDark: string,
      borderLight: string,
      borderDark: string,
      numCols = 1
    ) => {
      if (!items.length) return;
      const zw = ZONE_PAD_X * 2 + numCols * CARD_W + (numCols - 1) * GAP_X;
      zoneBoxes.push({
        id,
        label,
        x: curX,
        y: TOP_Y,
        w: zw,
        h: zoneH,
        tint: boardLight ? tintLight : tintDark,
        border: boardLight ? borderLight : borderDark,
      });
      const rows = Math.ceil(items.length / numCols);
      const blockH = rows * cardH + (rows - 1) * GAP_Y;
      const startY = TOP_Y + ZONE_PAD_TOP + (innerH - blockH) / 2;

      items.forEach((n, idx) => {
        const c = idx % numCols;
        const r = Math.floor(idx / numCols);
        positions[n.id] = {
          x: curX + ZONE_PAD_X + c * (CARD_W + GAP_X),
          y: startY + r * (cardH + GAP_Y),
          w: CARD_W,
          h: cardH,
          zone: id,
          node: n,
        };
      });
      curX += zw + COL_GAP;
    };

    const isMultiDeployed = Boolean(deploymentBoundaries?.is_multi_service_deployment);
    const coreZoneTitle = isMultiDeployed
      ? "INDEPENDENTLY DEPLOYED SERVICES"
      : `${(deploymentBoundaries?.primary_backend_label || "BACKEND APPLICATION").replace(/`/g, "").toUpperCase()} — MODULES & WORKERS`;

    placeColumn("edge", "DEPLOYED EDGE & CLIENT", edgeNodes, SIDE_H, "#f8fbff", "#0f172a", "#dbeafe", "#1e3a5f", 1);
    placeColumn("core", coreZoneTitle, coreNodes, CORE_H, "#f8fafc", "#111827", "#cbd5e1", "#334155", coreCols);
    placeColumn("data", "INFRASTRUCTURE SERVICES", dataNodes, SIDE_H, "#f0fdf4", "#0a1f18", "#bbf7d0", "#14532d", 1);
    placeColumn("external", "EXTERNAL SYSTEMS", extNodes, SIDE_H, "#faf8ff", "#17112b", "#e9d5ff", "#3b2366", 1);

    const svgW = Math.max(920, curX - COL_GAP + OUTER_X);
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

  // When nothing is hovered/selected, draw clean cross-zone edges (and reveal service<->service internal edges on hover/click so there's zero spaghetti!)
  const visibleEdges = useMemo(() => {
    if (activeFocusId) {
      return edges.filter((e) => e.source === activeFocusId || e.target === activeFocusId);
    }
    return edges.filter((e) => {
      const s = layout.positions[e.source];
      const t = layout.positions[e.target];
      return s && t && s.zone !== t.zone;
    });
  }, [edges, activeFocusId, layout.positions]);

  return (
    <div className="w-full overflow-x-auto">
      <svg
        viewBox={`0 0 ${layout.svgW} ${layout.svgH}`}
        className="w-full h-auto min-w-[820px] select-none"
        role="img"
        aria-label="Individual Service Discovery Map"
      >
        <defs>
          <filter id="sd2-shadow" x="-6%" y="-6%" width="112%" height="118%">
            <feDropShadow dx="0" dy="2" stdDeviation="3" floodColor="#0f172a" floodOpacity={boardLight ? "0.08" : "0.35"} />
          </filter>
          <marker id="sd2-arr-service" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#3b82f6" />
          </marker>
          <marker id="sd2-arr-datastore" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#10b981" />
          </marker>
          <marker id="sd2-arr-external" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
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
            {projectName} — Individual Services &amp; Connections
          </text>
          <text x={34} y={33} fill={textSub} fontSize="10.5" fontWeight="500">
            Hover or click any service to spotlight every service, database, and external API it talks to
          </text>
        </g>

        {/* Legend */}
        <g transform={`translate(${layout.svgW - 228}, 12)`}>
          <rect x={0} y={0} width={206} height={52} rx={8} fill={boardLight ? "#f8fafc" : "#111827"} stroke={cardBorder} strokeWidth={1} />
          <line x1={12} y1={14} x2={34} y2={14} stroke="#3b82f6" strokeWidth={2} markerEnd="url(#sd2-arr-service)" />
          <text x={44} y={17.5} fill={textMain} fontSize="9.5" fontWeight="600">Service → Service</text>
          <line x1={12} y1={28} x2={34} y2={28} stroke="#10b981" strokeWidth={2} markerEnd="url(#sd2-arr-datastore)" />
          <text x={44} y={31.5} fill={textMain} fontSize="9.5" fontWeight="600">Service → DB / Broker</text>
          <line x1={12} y1={42} x2={34} y2={42} stroke="#7c3aed" strokeWidth={1.8} strokeDasharray="4 3" markerEnd="url(#sd2-arr-external)" />
          <text x={44} y={45.5} fill={textMain} fontSize="9.5" fontWeight="600">Service → External API</text>
        </g>

        {/* Zone Frames */}
        {layout.zoneBoxes.map((zb) => (
          <g key={zb.id}>
            <rect x={zb.x} y={zb.y} width={zb.w} height={zb.h} rx={12} fill={zb.tint} stroke={zb.border} strokeWidth={1.25} />
            <text x={zb.x + 14} y={zb.y + 18} fill={boardLight ? "#64748b" : "#94a3b8"} fontSize="9" fontWeight="800" letterSpacing="0.09em">
              {zb.label}
            </text>
          </g>
        ))}

        {/* Connectors */}
        {visibleEdges.map((e, idx) => {
          const s = layout.positions[e.source];
          const t = layout.positions[e.target];
          if (!s || !t) return null;

          const color =
            e.target_type === "datastore" ? "#10b981" : e.target_type === "external" ? "#7c3aed" : "#3b82f6";
          const dash = e.target_type === "external" || !e.verified ? "5 4" : undefined;
          const marker = `url(#sd2-arr-${e.target_type})`;

          let d = "";
          let lx = 0;
          let ly = 0;

          const sameXCol = Math.abs(s.x - t.x) < 10;
          if (sameXCol) {
            // Vertical peer service call inside same column -> gentle right-side arc
            const x1 = s.x + s.w;
            const y1 = s.y + s.h / 2;
            const x2 = t.x + t.w;
            const y2 = t.y + t.h / 2;
            const bulge = x1 + 22;
            d = `M ${x1} ${y1} C ${bulge} ${y1}, ${bulge} ${y2}, ${x2 + 2} ${y2}`;
            lx = bulge + 6;
            ly = (y1 + y2) / 2;
          } else {
            const forward = s.x < t.x;
            const x1 = forward ? s.x + s.w : s.x;
            const y1 = s.y + s.h / 2;
            const x2 = forward ? t.x - 4 : t.x + t.w + 4;
            const y2 = t.y + t.h / 2;
            const cOff = Math.min(Math.abs(x2 - x1) * 0.45, 76);
            d = `M ${x1} ${y1} C ${forward ? x1 + cOff : x1 - cOff} ${y1}, ${forward ? x2 - cOff : x2 + cOff} ${y2}, ${x2} ${y2}`;
            lx = (x1 + x2) / 2;
            ly = (y1 + y2) / 2 - 6;
          }

          const showPill = Boolean(activeFocusId && e.label);
          const pillW = Math.max(46, e.label.length * 5.2 + 12);

          return (
            <g key={`sd2_e_${idx}`} opacity={activeFocusId ? 0.95 : 0.48}>
              <path
                d={d}
                fill="none"
                stroke={color}
                strokeWidth={activeFocusId ? 2.2 : 1.4}
                strokeDasharray={dash}
                markerEnd={marker}
              />
              {showPill && (
                <g transform={`translate(${lx - pillW / 2}, ${ly - 7})`}>
                  <rect x={0} y={0} width={pillW} height={14} rx={4} fill={pillBg} stroke={cardBorder} strokeWidth={0.8} />
                  <text x={pillW / 2} y={10} textAnchor="middle" fill={color} fontSize="7.8" fontWeight="700">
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
          const clipId = `sd2_clip_${node.id.replace(/[^A-Za-z0-9_]/g, "_")}`;

          // Build up to 3 super-scannable high-level "Talks to" lines right on the card!
          const cardLines: Array<{ dot: string; text: string }> = [];
          if (node.zone === "core" || node.zone === "edge") {
            if (node.talks_to_services.length > 0) {
              cardLines.push({ dot: "#3b82f6", text: `Services: ${compactList(node.talks_to_services, 18)}` });
            }
            if (node.talks_to_datastores.length > 0) {
              cardLines.push({ dot: "#10b981", text: `DB/Queue: ${compactList(node.talks_to_datastores, 17)}` });
            }
            if (node.talks_to_external.length > 0) {
              cardLines.push({ dot: "#7c3aed", text: `External: ${compactList(node.talks_to_external, 17)}` });
            }
            if (cardLines.length === 0) {
              cardLines.push({ dot: pal.dot, text: node.called_by.length ? `Used by ${compactList(node.called_by, 18)}` : "Standalone service" });
            }
          } else {
            cardLines.push({
              dot: pal.dot,
              text: node.called_by.length ? `Used by: ${compactList(node.called_by, 18)}` : node.subtitle,
            });
            cardLines.push({
              dot: "#94a3b8",
              text: `${node.called_by.length} service(s) connected`,
            });
          }

          const maxLines = h >= 100 ? 3 : 2;
          const shownLines = cardLines.slice(0, maxLines);

          return (
            <g
              key={node.id}
              transform={`translate(${x}, ${y})`}
              opacity={isRelated ? 1 : 0.28}
              onMouseEnter={() => onHover(node.id)}
              onMouseLeave={() => onHover(null)}
              onClick={() => onSelect(node)}
              className="cursor-pointer"
            >
              <title>{`${node.name}: ${node.description}`}</title>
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
                filter="url(#sd2-shadow)"
              />

              <g clipPath={`url(#${clipId})`}>
                <rect x={0} y={0} width={w} height={36} fill={pal.header} />
              </g>

              <ServiceGlyph icon={node.icon} x={10} y={11} />
              <text x={30} y={16.5} fill="#ffffff" fontSize="11" fontWeight="700">
                {node.name.length > 21 ? `${node.name.slice(0, 20)}…` : node.name}
              </text>
              <text x={30} y={29} fill="rgba(255,255,255,0.88)" fontSize="8.1" fontWeight="600">
                {(() => {
                  const sub = node.boundary_label ? `${node.boundary_label}` : node.subtitle || "";
                  return sub.length > 26 ? `${sub.slice(0, 25)}…` : sub;
                })()}
              </text>

              {shownLines.map((ln, lIdx) => {
                const ly = 51 + lIdx * 19;
                return (
                  <g key={lIdx}>
                    <circle cx={13} cy={ly - 3} r={2.3} fill={ln.dot} />
                    <text x={22} y={ly} fill={boardLight ? "#334155" : "#cbd5e1"} fontSize="8.8" fontWeight="500">
                      {ln.text.length > 28 ? `${ln.text.slice(0, 27)}…` : ln.text}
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

export function ServiceMapView({
  systemModel,
  onAskTutor,
}: {
  systemModel: any;
  onAskTutor: (prompt: string, action?: string) => void;
}) {
  const serviceMap = systemModel?.service_map || { services: [], edges: [], mermaid: null };
  const orgTopo = systemModel?.organization_topology || null;
  const commGraph = serviceMap.service_communication_graph;

  const [viewMode, setViewMode] = useState<ServiceViewMode>("flow");
  const [boardLight, setBoardLight] = useState(true);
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

  // Prefer backend individual `service_communication_graph`; fallback gracefully to raw `service_map.services`
  const { nodes, edges } = useMemo(() => {
    if (commGraph?.nodes?.length > 0) {
      return {
        nodes: commGraph.nodes as ServiceCommNode[],
        edges: (commGraph.edges || []) as ServiceCommEdge[],
      };
    }
    const fallbackNodes: ServiceCommNode[] = (serviceMap.services || []).map((s: any) => ({
      id: String(s.id),
      name: String(s.name),
      subtitle: String(s.kind || "service"),
      zone: s.kind === "external_provider" ? "external" : s.kind === "datastore" || s.kind === "broker" ? "data" : s.kind === "proxy" ? "edge" : "core",
      category: String(s.kind || "service"),
      accent: s.kind === "datastore" ? "blue" : s.kind === "broker" ? "red" : s.kind === "external_provider" ? "purple" : "indigo",
      icon: s.kind === "datastore" ? "db" : s.kind === "broker" ? "broker" : s.kind === "external_provider" ? "cloud" : "api",
      description: s.description || "",
      talks_to_services: [],
      talks_to_datastores: [],
      talks_to_external: [],
      called_by: [],
    }));
    return { nodes: fallbackNodes, edges: [] as ServiceCommEdge[] };
  }, [commGraph, serviceMap.services]);

  const coreServices = useMemo(() => nodes.filter((n) => n.zone === "core" || n.zone === "edge"), [nodes]);
  const selectedNode = useMemo(() => nodes.find((n) => n.id === selectedId) || null, [nodes, selectedId]);
  const hoveredNode = useMemo(() => nodes.find((n) => n.id === hoveredId) || null, [nodes, hoveredId]);
  const activePreviewNode = hoveredNode || selectedNode;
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
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Executive Individual Service Discovery Flow Board */}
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
            <span className="font-semibold text-sm truncate">Service Discovery &amp; Communication Map</span>
            <Badge variant="outline" className="text-[10px] hidden sm:inline-flex">
              {nodes.filter((n) => n.zone === "core").length} Services · {edges.length} Links
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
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
            ) : nodes.length > 0 ? (
              <div
                className="space-y-5 origin-top-left transition-transform duration-150"
                style={{ transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})` }}
              >
                {/* 6-Category Deployment Boundary Truth Bar (Never confuses Python modules with microservices!) */}
                {commGraph?.deployment_boundaries && (
                  <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-secondary/25 px-3.5 py-2.5 text-[11px]">
                    <span className="font-bold uppercase tracking-wider text-[10px] text-muted-foreground mr-1">
                      Deployment Boundaries ({commGraph.deployment_boundaries.evidence_source}):
                    </span>
                    {[
                      { k: "deployed_services", label: "Deployed Services", style: BOUNDARY_BADGE_STYLES.deployed_service },
                      { k: "background_workers", label: "Background Workers", style: BOUNDARY_BADGE_STYLES.background_worker },
                      { k: "application_modules", label: "App Modules (in-process)", style: BOUNDARY_BADGE_STYLES.application_module },
                      { k: "internal_components", label: "Internal Components", style: BOUNDARY_BADGE_STYLES.internal_component },
                      { k: "infrastructure_services", label: "Infra Services", style: BOUNDARY_BADGE_STYLES.infrastructure_service },
                      { k: "external_systems", label: "External Systems", style: BOUNDARY_BADGE_STYLES.external_system },
                    ].map((cat) => {
                      const cnt = (commGraph.deployment_boundaries[cat.k] || []).length;
                      if (!cnt) return null;
                      return (
                        <span key={cat.k} className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-medium ${cat.style}`}>
                          {cnt} {cat.label}
                        </span>
                      );
                    })}
                  </div>
                )}

                <div className="rounded-xl border border-border shadow-sm overflow-hidden">
                  <ServiceDiscoveryBoardSvg
                    nodes={nodes}
                    edges={edges}
                    deploymentBoundaries={commGraph?.deployment_boundaries}
                    boardLight={boardLight}
                    projectName={projectName}
                    selectedId={selectedId}
                    hoveredId={hoveredId}
                    onHover={setHoveredId}
                    onSelect={(node) => setSelectedId(node.id === selectedId ? null : node.id)}
                  />

                  {/* Live Hover Responsibility Preview Strip (instant 1-2 liner on hover!) */}
                  <div className="border-t border-border bg-secondary/40 px-4 py-2.5 min-h-[54px] flex items-center gap-3 transition-all">
                    {activePreviewNode ? (
                      <>
                        <span
                          className="h-3 w-3 rounded-full shrink-0"
                          style={{ backgroundColor: (ACCENTS[activePreviewNode.accent] || ACCENTS.indigo).header }}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-xs font-bold text-foreground">{activePreviewNode.name}</span>
                            {activePreviewNode.boundary_label && (
                              <span className={`rounded border px-1.5 py-0 text-[10px] font-semibold ${BOUNDARY_BADGE_STYLES[activePreviewNode.boundary_category || "application_module"] || ""}`}>
                                {activePreviewNode.boundary_label}
                              </span>
                            )}
                            {activePreviewNode.parent_deployed_service && (
                              <span className="text-[10px] text-muted-foreground">
                                Runs inside {activePreviewNode.parent_deployed_service.replace(/`/g, "")}
                              </span>
                            )}
                          </div>
                          <p className="text-xs text-foreground/85 leading-snug mt-0.5">
                            {activePreviewNode.description}
                          </p>
                        </div>
                      </>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        Hover over any deployed service, in-process module, infrastructure container, or external system above to see what it is responsible for.
                      </p>
                    )}
                  </div>
                </div>

                {/* High-Level "Who Talks to Whom" Summary Matrix */}
                <section className="rounded-xl border border-border bg-background/80 p-4 sm:p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-bold tracking-tight">Who Talks to Whom (High-Level)</h3>
                    <span className="text-[11px] text-muted-foreground">
                      Hover a row to spotlight on the diagram · Click for details
                    </span>
                  </div>

                  <div className="divide-y divide-border/70">
                    {coreServices.map((svc) => {
                      const isActive = selectedId === svc.id || hoveredId === svc.id;
                      const hasAnyTarget =
                        svc.talks_to_services.length > 0 ||
                        svc.talks_to_datastores.length > 0 ||
                        svc.talks_to_external.length > 0;
                      return (
                        <button
                          key={svc.id}
                          type="button"
                          onMouseEnter={() => setHoveredId(svc.id)}
                          onMouseLeave={() => setHoveredId(null)}
                          onClick={() => setSelectedId(svc.id === selectedId ? null : svc.id)}
                          className={`flex w-full flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 py-2.5 px-2.5 text-left rounded-lg transition-colors ${
                            isActive ? "bg-primary/8" : "hover:bg-secondary/40"
                          }`}
                        >
                          <div className="sm:w-72 shrink-0 min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                              <span
                                className="h-2.5 w-2.5 rounded-full shrink-0"
                                style={{ backgroundColor: (ACCENTS[svc.accent] || ACCENTS.indigo).header }}
                              />
                              <span className="font-semibold text-xs truncate text-foreground">{svc.name}</span>
                              {svc.boundary_label && (
                                <span className={`rounded border px-1.5 py-0 text-[9px] font-semibold ${BOUNDARY_BADGE_STYLES[svc.boundary_category || "application_module"] || ""}`}>
                                  {svc.boundary_label}
                                </span>
                              )}
                            </div>
                            {svc.description && (
                              <p className="mt-0.5 pl-4 text-[11px] text-muted-foreground line-clamp-2 leading-snug">
                                {svc.description}
                              </p>
                            )}
                          </div>

                          <ArrowRight className="hidden sm:block h-3.5 w-3.5 text-muted-foreground shrink-0" />

                          <div className="flex flex-wrap items-center gap-1.5 flex-1">
                            {svc.talks_to_services.map((t) => (
                              <span
                                key={`s_${t}`}
                                className="inline-flex items-center gap-1 rounded-md border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 text-[11px] font-medium text-blue-600 dark:text-blue-400"
                              >
                                <Server className="h-2.5 w-2.5" /> {t}
                              </span>
                            ))}
                            {svc.talks_to_datastores.map((t) => (
                              <span
                                key={`d_${t}`}
                                className="inline-flex items-center gap-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-400"
                              >
                                <Database className="h-2.5 w-2.5" /> {t}
                              </span>
                            ))}
                            {svc.talks_to_external.map((t) => (
                              <span
                                key={`e_${t}`}
                                className="inline-flex items-center gap-1 rounded-md border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 text-[11px] font-medium text-violet-700 dark:text-violet-400"
                              >
                                <Cloud className="h-2.5 w-2.5" /> {t}
                              </span>
                            ))}
                            {!hasAnyTarget && (
                              <span className="text-[11px] text-muted-foreground">
                                {svc.called_by.length ? `Called by ${svc.called_by.slice(0, 3).join(", ")}` : "Internal helper / leaf service"}
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </section>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground text-center py-8">
                No runtime services detected yet.
              </p>
            )}
          </div>

          {/* Click-to-Inspect Slide-Over Drawer */}
          {selectedNode && (
            <aside className="w-full sm:w-80 lg:w-96 shrink-0 border-l border-border bg-card overflow-y-auto p-4 space-y-4 shadow-xl">
              <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`rounded border px-1.5 py-0 text-[10px] font-bold uppercase tracking-wider ${BOUNDARY_BADGE_STYLES[selectedNode.boundary_category || "application_module"] || "text-primary"}`}>
                      {selectedNode.boundary_label || selectedNode.subtitle}
                    </span>
                  </div>
                  <h3 className="text-sm font-bold mt-1">{selectedNode.name}</h3>
                  {selectedNode.parent_deployed_service && (
                    <p className="text-[11px] text-muted-foreground mt-0.5">
                      Runs inside: <strong>{selectedNode.parent_deployed_service.replace(/`/g, "")}</strong>
                    </p>
                  )}
                  {selectedNode.deployment_evidence && (
                    <p className="text-[10px] text-muted-foreground mt-0.5">
                      Boundary evidence: {selectedNode.deployment_evidence.replace(/`/g, "")}
                    </p>
                  )}
                </div>
                <button type="button" onClick={() => setSelectedId(null)} className="rounded-lg p-1 text-muted-foreground hover:bg-secondary">
                  <X className="h-4 w-4" />
                </button>
              </div>

              <p className="text-xs text-foreground/90 leading-relaxed">{selectedNode.description}</p>

              <div className="space-y-3 text-xs">
                {selectedNode.talks_to_services.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="font-semibold flex items-center gap-1 text-blue-600 dark:text-blue-400">
                      <ArrowUpRight className="h-3.5 w-3.5" /> Talks to Services ({selectedNode.talks_to_services.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedNode.talks_to_services.map((t) => (
                        <Badge key={t} variant="secondary" className="text-[11px]">{t}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                {selectedNode.talks_to_datastores.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="font-semibold flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                      <Database className="h-3.5 w-3.5" /> Talks to Databases / Brokers ({selectedNode.talks_to_datastores.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedNode.talks_to_datastores.map((t) => (
                        <Badge key={t} variant="outline" className="text-[11px]">{t}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                {selectedNode.talks_to_external.length > 0 && (
                  <div className="space-y-1.5">
                    <p className="font-semibold flex items-center gap-1 text-violet-600 dark:text-violet-400">
                      <Cloud className="h-3.5 w-3.5" /> Talks to External APIs ({selectedNode.talks_to_external.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedNode.talks_to_external.map((t) => (
                        <Badge key={t} variant="outline" className="text-[11px]">{t}</Badge>
                      ))}
                    </div>
                  </div>
                )}

                {selectedNode.called_by.length > 0 && (
                  <div className="space-y-1.5 pt-2 border-t border-border">
                    <p className="font-semibold flex items-center gap-1 text-foreground">
                      <ArrowDownLeft className="h-3.5 w-3.5 text-primary" /> Called By ({selectedNode.called_by.length})
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedNode.called_by.map((c) => (
                        <Badge key={c} variant="secondary" className="text-[11px]">{c}</Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <Button
                size="xs"
                variant="outline"
                className="w-full"
                onClick={() =>
                  onAskTutor(
                    `Explain concisely what "${selectedNode.name}" does, which services/databases/APIs it talks to, and what happens if it fails.`,
                    "question"
                  )
                }
              >
                <Sparkles className="h-3.5 w-3.5" /> Ask Tutor About {selectedNode.name}
              </Button>
            </aside>
          )}
        </div>
      </div>
    </div>
  );
}
