"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { PatientSummary, UmapCell } from "@/lib/api";

interface Props {
  patients: PatientSummary[];
  atlasCells: UmapCell[];
  patientCells: UmapCell[];
  selectedId: string;
  onSelectPatient: (id: string) => void;
}

const CELL_COLORS: Record<string, string> = {
  Cancer_cell: "#dc2626",
  T_cell: "#0284c7",
  B_cell: "#7c3aed",
  Myeloid_cell: "#d97706",
  Fibroblast: "#78716c",
  Endothelial_cell: "#0d9488",
  Mast_cell: "#db2777",
  pDC: "#4f46e5",
};

const LABEL_BADGE: Record<string, string> = {
  E: "bg-emerald-50 text-emerald-800 border-emerald-200",
  NE: "bg-rose-50 text-rose-800 border-rose-200",
  Unlabeled: "bg-zinc-100 text-zinc-700 border-zinc-200",
};

export default function CohortExplorer({
  patients,
  atlasCells,
  patientCells,
  selectedId,
  onSelectPatient,
}: Props) {
  const [bcFilter, setBcFilter] = useState<string>("ALL");
  const [expFilter, setExpFilter] = useState<string>("ALL");
  const [viewMode, setViewMode] = useState<"umap" | "shifts">("umap");
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const filteredPatients = useMemo(() => {
    return patients.filter((p) => {
      const matchBc = bcFilter === "ALL" || p.BC_type === bcFilter;
      const matchExp = expFilter === "ALL" || p.true_label === expFilter;
      return matchBc && matchExp;
    });
  }, [patients, bcFilter, expFilter]);

  const filteredIds = useMemo(
    () => new Set(filteredPatients.map((p) => p.patient_id)),
    [filteredPatients],
  );

  // Render Single-Cell UMAP on HTML5 Canvas for 60fps clarity
  useEffect(() => {
    if (viewMode !== "umap" || !canvasRef.current || atlasCells.length === 0)
      return;
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const width = 340;
    const height = 250;
    canvas.width = width * dpr;
    canvas.height = height * dpr;
    ctx.scale(dpr, dpr);

    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = "#fafaf9";
    ctx.fillRect(0, 0, width, height);

    const xs = atlasCells.map((c) => c.umap_1);
    const ys = atlasCells.map((c) => c.umap_2);
    const minX = Math.min(...xs);
    const maxX = Math.max(...xs);
    const minY = Math.min(...ys);
    const maxY = Math.max(...ys);
    const pad = 18;

    const toX = (v: number) =>
      pad + ((v - minX) / (maxX - minX || 1)) * (width - pad * 2);
    const toY = (v: number) =>
      height - pad - ((v - minY) / (maxY - minY || 1)) * (height - pad * 2);

    // Subtle gridlines
    ctx.strokeStyle = "#e7e5e4";
    ctx.lineWidth = 0.75;
    for (let i = 1; i < 4; i++) {
      ctx.beginPath();
      ctx.moveTo((width / 4) * i, 0);
      ctx.lineTo((width / 4) * i, height);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, (height / 4) * i);
      ctx.lineTo(width, (height / 4) * i);
      ctx.stroke();
    }

    // Background cohort cells
    for (const cell of atlasCells) {
      const isCohortMatch = filteredIds.has(cell.patient_id);
      ctx.beginPath();
      ctx.arc(toX(cell.umap_1), toY(cell.umap_2), 1.8, 0, Math.PI * 2);
      ctx.fillStyle = isCohortMatch
        ? (CELL_COLORS[cell.cell_type] || "#71717a") + "45"
        : "#d4d4d830";
      ctx.fill();
    }

    // Highlight selected patient's cells on top
    for (const cell of patientCells) {
      ctx.beginPath();
      ctx.arc(toX(cell.umap_1), toY(cell.umap_2), 2.8, 0, Math.PI * 2);
      ctx.fillStyle = CELL_COLORS[cell.cell_type] || "#18181b";
      ctx.fill();
      if (cell.timepoint.toLowerCase() === "on") {
        ctx.strokeStyle = "#18181b";
        ctx.lineWidth = 0.8;
        ctx.stroke();
      }
    }
  }, [atlasCells, patientCells, filteredIds, viewMode]);

  return (
    <section className="flex flex-col bg-white border border-stone-200 rounded-lg overflow-hidden">
      <div className="px-4 py-3 border-b border-stone-200 flex items-center justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-wider text-stone-500 font-medium">
            01 / Cohort Explorer
          </p>
          <h2 className="text-sm font-semibold text-zinc-900">
            42-Patient TME &amp; UMAP Atlas
          </h2>
        </div>
        <div className="inline-flex rounded-md border border-stone-200 p-0.5 bg-stone-50 text-xs">
          <button
            onClick={() => setViewMode("umap")}
            className={`px-2 py-1 rounded ${
              viewMode === "umap"
                ? "bg-white shadow-xs font-medium text-zinc-900"
                : "text-stone-500"
            }`}
          >
            UMAP
          </button>
          <button
            onClick={() => setViewMode("shifts")}
            className={`px-2 py-1 rounded ${
              viewMode === "shifts"
                ? "bg-white shadow-xs font-medium text-zinc-900"
                : "text-stone-500"
            }`}
          >
            Pre→On
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="px-4 py-2.5 border-b border-stone-200 bg-stone-50/60 space-y-2">
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] text-stone-500 w-12">Subtype</span>
          {["ALL", "TNBC", "HER2+", "ER+"].map((bc) => (
            <button
              key={bc}
              onClick={() => setBcFilter(bc)}
              className={`px-2 py-0.5 text-xs rounded border transition-colors ${
                bcFilter === bc
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-white text-stone-600 border-stone-200 hover:border-stone-400"
              }`}
            >
              {bc}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-1.5 flex-wrap">
          <span className="text-[11px] text-stone-500 w-12">Status</span>
          {["ALL", "E", "NE", "Unlabeled"].map((st) => (
            <button
              key={st}
              onClick={() => setExpFilter(st)}
              className={`px-2 py-0.5 text-xs rounded border transition-colors ${
                expFilter === st
                  ? "bg-zinc-900 text-white border-zinc-900"
                  : "bg-white text-stone-600 border-stone-200 hover:border-stone-400"
              }`}
            >
              {st}
            </button>
          ))}
        </div>
      </div>

      {/* Interactive Plot Area */}
      <div className="p-3 border-b border-stone-200">
        {viewMode === "umap" ? (
          <div>
            <canvas
              ref={canvasRef}
              className="w-full h-62.5 rounded border border-stone-200"
            />
            <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-stone-600">
              {Object.entries(CELL_COLORS)
                .slice(0, 6)
                .map(([name, color]) => (
                  <span key={name} className="inline-flex items-center gap-1">
                    <span
                      className="w-2 h-2 rounded-full"
                      style={{ backgroundColor: color }}
                    />
                    {name.replace("_cell", "")}
                  </span>
                ))}
            </div>
            <p className="mt-1 text-[10px] text-stone-400">
              Bold dots = {selectedId} cells (outlined = On-treatment Day 12)
            </p>
          </div>
        ) : (
          <svg
            viewBox="0 0 340 250"
            className="w-full h-62.5 bg-[#fafaf9] rounded border border-stone-200"
          >
            <text
              x="170"
              y="242"
              textAnchor="middle"
              fontSize="9"
              fill="#78716c"
            >
              Pre-Treatment T-Cell Fraction → Day 12 On-Treatment Shift
            </text>
            <text
              x="12"
              y="125"
              textAnchor="middle"
              fontSize="9"
              fill="#78716c"
              transform="rotate(-90 12 125)"
            >
              Cancer Cell Fraction
            </text>
            {filteredPatients.map((p) => {
              const tPre = p.pre_composition["T_cell"] ?? 0;
              const cPre = p.pre_composition["Cancer_cell"] ?? 0;
              const tOn = p.on_composition["T_cell"] ?? tPre;
              const cOn = p.on_composition["Cancer_cell"] ?? cPre;
              const x1 = 30 + tPre * 285;
              const y1 = 220 - cPre * 195;
              const x2 = 30 + tOn * 285;
              const y2 = 220 - cOn * 195;
              const active = p.patient_id === selectedId;
              const stroke =
                p.true_label === "E"
                  ? "#15803d"
                  : p.true_label === "NE"
                    ? "#be123c"
                    : "#52525b";

              return (
                <g
                  key={p.patient_id}
                  onClick={() => onSelectPatient(p.patient_id)}
                  className="cursor-pointer"
                >
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke={stroke}
                    strokeWidth={active ? 2.2 : 1}
                    strokeOpacity={active ? 1 : 0.45}
                  />
                  <circle
                    cx={x1}
                    cy={y1}
                    r={active ? 3.5 : 2}
                    fill="#fff"
                    stroke={stroke}
                    strokeWidth={1.2}
                  />
                  <circle
                    cx={x2}
                    cy={y2}
                    r={active ? 4.5 : 2.5}
                    fill={stroke}
                  />
                </g>
              );
            })}
          </svg>
        )}
      </div>

      {/* Patient Directory List */}
      <div className="flex-1 overflow-y-auto max-h-85 divide-y divide-stone-100">
        {filteredPatients.map((p) => {
          const isSelected = p.patient_id === selectedId;
          return (
            <button
              key={p.patient_id}
              onClick={() => onSelectPatient(p.patient_id)}
              className={`w-full px-4 py-2.5 text-left flex items-center justify-between transition-colors ${
                isSelected ? "bg-stone-100" : "hover:bg-stone-50"
              }`}
            >
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-zinc-900">
                    {p.patient_id}
                  </span>
                  <span className="text-[11px] text-stone-500">
                    {p.BC_type}
                  </span>
                </div>
                <p className="text-[11px] text-stone-500 tabular-nums mt-0.5">
                  k_exp:{" "}
                  <span className="font-mono text-zinc-800">
                    {p.calibrated_k_exp !== null
                      ? p.calibrated_k_exp.toFixed(3)
                      : "—"}
                  </span>
                  {p.responder_probability !== null && (
                    <>
                      {" · "}P(E):{" "}
                      <span className="font-mono text-zinc-800">
                        {(p.responder_probability * 100).toFixed(0)}%
                      </span>
                    </>
                  )}
                </p>
              </div>
              <span
                className={`text-[10px] font-medium px-2 py-0.5 rounded border ${
                  LABEL_BADGE[p.true_label] || LABEL_BADGE.Unlabeled
                }`}
              >
                {p.true_label === "Unlabeled"
                  ? `Pred: ${p.predicted_label}`
                  : p.true_label}
              </span>
            </button>
          );
        })}
      </div>
    </section>
  );
}
