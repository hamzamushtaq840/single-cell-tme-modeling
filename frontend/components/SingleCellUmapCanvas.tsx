"use client";

import React, { useEffect, useMemo, useRef } from "react";
import { CELL_TYPES, UmapCell } from "@/lib/api";

interface Props {
  atlasCells: UmapCell[];
  selectedPatientId: string;
  timepointFilter: "Both" | "Pre" | "On";
  height?: number;
}

export default function SingleCellUmapCanvas({
  atlasCells,
  selectedPatientId,
  timepointFilter,
  height = 360,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const colorMap = useMemo(() => {
    const m: Record<string, string> = {};
    CELL_TYPES.forEach((c) => {
      m[c.key] = c.color;
    });
    return m;
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || atlasCells.length === 0) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    if (rect.width === 0 || rect.height === 0) return;

    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;
    ctx.scale(dpr, dpr);

    const w = rect.width;
    const h = rect.height;

    ctx.fillStyle = "#F8FAFC";
    ctx.fillRect(0, 0, w, h);

    ctx.strokeStyle = "#E2E8F0";
    ctx.lineWidth = 1;
    for (let gx = 1; gx < 4; gx++) {
      ctx.beginPath();
      ctx.moveTo((w * gx) / 4, 0);
      ctx.lineTo((w * gx) / 4, h);
      ctx.stroke();
    }
    for (let gy = 1; gy < 4; gy++) {
      ctx.beginPath();
      ctx.moveTo(0, (h * gy) / 4);
      ctx.lineTo(w, (h * gy) / 4);
      ctx.stroke();
    }

    let minX = Infinity,
      maxX = -Infinity,
      minY = Infinity,
      maxY = -Infinity;
    for (let i = 0; i < atlasCells.length; i++) {
      const { umap_1, umap_2 } = atlasCells[i];
      if (umap_1 < minX) minX = umap_1;
      if (umap_1 > maxX) maxX = umap_1;
      if (umap_2 < minY) minY = umap_2;
      if (umap_2 > maxY) maxY = umap_2;
    }

    const pad = 22;
    const spanX = maxX - minX || 1;
    const spanY = maxY - minY || 1;
    const toPx = (ux: number, uy: number) => [
      pad + ((ux - minX) / spanX) * (w - pad * 2),
      h - (pad + ((uy - minY) / spanY) * (h - pad * 2)),
    ];

    const clusterSums: Record<string, { x: number; y: number; n: number }> = {};

    for (let i = 0; i < atlasCells.length; i++) {
      const cell = atlasCells[i];
      if (!clusterSums[cell.cell_type]) {
        clusterSums[cell.cell_type] = { x: 0, y: 0, n: 0 };
      }
      clusterSums[cell.cell_type].x += cell.umap_1;
      clusterSums[cell.cell_type].y += cell.umap_2;
      clusterSums[cell.cell_type].n += 1;

      if (cell.patient_id === selectedPatientId) continue;
      const [px, py] = toPx(cell.umap_1, cell.umap_2);
      ctx.fillStyle = "rgba(148, 163, 184, 0.25)";
      ctx.beginPath();
      ctx.arc(px, py, 2.0, 0, Math.PI * 2);
      ctx.fill();
    }

    for (let i = 0; i < atlasCells.length; i++) {
      const cell = atlasCells[i];
      if (cell.patient_id !== selectedPatientId) continue;
      if (
        timepointFilter !== "Both" &&
        cell.timepoint.toLowerCase() !== timepointFilter.toLowerCase()
      ) {
        continue;
      }
      const [px, py] = toPx(cell.umap_1, cell.umap_2);
      ctx.fillStyle = colorMap[cell.cell_type] || "#10B981";
      ctx.beginPath();
      ctx.arc(px, py, 4.2, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "#FFFFFF";
      ctx.lineWidth = 1.0;
      ctx.stroke();
    }

    ctx.font = "600 11px ui-sans-serif, system-ui, sans-serif";
    ctx.fillStyle = "#334155";
    Object.entries(clusterSums).forEach(([ct, acc]) => {
      if (acc.n < 25) return;
      const [lx, ly] = toPx(acc.x / acc.n, acc.y / acc.n);
      const label = ct.replace("_cell", "").replace("_", " ");
      ctx.fillText(label, lx - 18, ly);
    });
  }, [atlasCells, selectedPatientId, timepointFilter, height, colorMap]);

  return (
    <canvas
      ref={canvasRef}
      style={{ height: `${height}px` }}
      className="block w-full rounded-xl border border-slate-200"
    />
  );
}
