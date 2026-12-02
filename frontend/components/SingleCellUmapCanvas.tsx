"use client";

import { useEffect, useMemo, useRef } from "react";
import { CELL_TYPES, UmapCell } from "@/lib/api";

interface Props {
  atlasCells: UmapCell[];
  selectedPatientId: string;
  timepointFilter: "Both" | "Pre" | "On";
  height?: number;
}

const COLOR_BY_TYPE: Record<string, string> = Object.fromEntries(
  CELL_TYPES.map((c) => [c.key, c.color]),
);

export default function SingleCellUmapCanvas({
  atlasCells,
  selectedPatientId,
  timepointFilter,
  height = 360,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  // Bounds and cluster centroids only depend on the atlas, so compute them once.
  const geometry = useMemo(() => {
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    const sums: Record<string, { x: number; y: number; n: number }> = {};

    for (const c of atlasCells) {
      if (c.umap_1 < minX) minX = c.umap_1;
      if (c.umap_1 > maxX) maxX = c.umap_1;
      if (c.umap_2 < minY) minY = c.umap_2;
      if (c.umap_2 > maxY) maxY = c.umap_2;
      const s = (sums[c.cell_type] ??= { x: 0, y: 0, n: 0 });
      s.x += c.umap_1;
      s.y += c.umap_2;
      s.n += 1;
    }

    const centroids = Object.entries(sums)
      .filter(([, s]) => s.n >= 25)
      .map(([type, s]) => ({ type, x: s.x / s.n, y: s.y / s.n }));

    return { minX, maxX, minY, maxY, centroids };
  }, [atlasCells]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || atlasCells.length === 0) return;

    const draw = () => {
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const rect = canvas.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;

      const dpr = window.devicePixelRatio || 1;
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const w = rect.width;
      const h = rect.height;
      const { minX, maxX, minY, maxY, centroids } = geometry;

      const pad = 24;
      const spanX = maxX - minX || 1;
      const spanY = maxY - minY || 1;
      const toPx = (ux: number, uy: number): [number, number] => [
        pad + ((ux - minX) / spanX) * (w - pad * 2),
        h - (pad + ((uy - minY) / spanY) * (h - pad * 2)),
      ];

      ctx.clearRect(0, 0, w, h);

      // Rest of the cohort, in neutral gray.
      ctx.fillStyle = "rgba(148, 163, 184, 0.3)";
      for (const c of atlasCells) {
        if (c.patient_id === selectedPatientId) continue;
        const [px, py] = toPx(c.umap_1, c.umap_2);
        ctx.beginPath();
        ctx.arc(px, py, 1.8, 0, Math.PI * 2);
        ctx.fill();
      }

      // Selected patient: the other timepoint is faint, the chosen one is solid.
      const wanted = timepointFilter.toLowerCase();
      for (const faintPass of [true, false]) {
        for (const c of atlasCells) {
          if (c.patient_id !== selectedPatientId) continue;
          const matches =
            timepointFilter === "Both" || c.timepoint.toLowerCase() === wanted;
          if (matches === faintPass) continue;

          const [px, py] = toPx(c.umap_1, c.umap_2);
          ctx.globalAlpha = faintPass ? 0.25 : 1;
          ctx.fillStyle = COLOR_BY_TYPE[c.cell_type] || "#10B981";
          ctx.beginPath();
          ctx.arc(px, py, faintPass ? 3 : 4, 0, Math.PI * 2);
          ctx.fill();
          if (!faintPass) {
            ctx.strokeStyle = "#FFFFFF";
            ctx.lineWidth = 1;
            ctx.stroke();
          }
        }
      }
      ctx.globalAlpha = 1;

      // Cluster labels.
      ctx.font = "500 11px ui-sans-serif, system-ui, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = "#334155";
      for (const c of centroids) {
        const [lx, ly] = toPx(c.x, c.y);
        ctx.fillText(c.type.replace("_cell", "").replace(/_/g, " "), lx, ly);
      }
    };

    draw();
    const observer = new ResizeObserver(draw);
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [atlasCells, geometry, selectedPatientId, timepointFilter]);

  return (
    <div
      className="relative w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-50"
      style={{ height }}
    >
      <canvas
        ref={canvasRef}
        className="block h-full w-full"
        aria-label="UMAP of single cells across the cohort"
        role="img"
      />
      {atlasCells.length === 0 && (
        <div className="absolute inset-0 flex items-center justify-center text-sm text-slate-500">
          Loading cells…
        </div>
      )}
    </div>
  );
}
