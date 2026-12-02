"use client";

import { OdeTrajectory } from "@/lib/api";

interface Props {
  trajectory: OdeTrajectory;
  baselineTrajectory: OdeTrajectory;
  realOnCancer: number;
  realOnTcell: number;
  compact?: boolean;
}

const COLORS = {
  cancer: "#E11D48",
  cancerFaint: "#FDA4AF",
  tcell: "#059669",
  tcellFaint: "#6EE7B7",
  drug: "#4F46E5",
  grid: "#E2E8F0",
  axis: "#64748B",
  anchor: "#94A3B8",
  day12: "#D97706",
  day12Text: "#B45309",
};

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

export default function OdeTimeSeriesSVG({
  trajectory,
  baselineTrajectory,
  realOnCancer,
  realOnTcell,
  compact = false,
}: Props) {
  const w = 440;
  const h = compact ? 195 : 230;
  const padL = 40;
  const padR = 14;
  const padT = 16;
  const padB = 28;
  const pw = w - padL - padR;
  const ph = h - padT - padB;

  const mapX = (day: number) => padL + (day / 60) * pw;
  const mapY = (val: number) => padT + (1 - clamp01(val)) * ph;
  // Drug concentration is plotted on its own scale (0 to 3).
  const mapDrugY = (d: number) => padT + (1 - clamp01(d / 3)) * ph;

  const toPath = (
    times: number[],
    vals: number[],
    yFn: (v: number) => number,
  ) =>
    times
      .map(
        (day, i) =>
          `${i === 0 ? "M" : "L"} ${mapX(day).toFixed(1)} ${yFn(vals[i] ?? 0).toFixed(1)}`,
      )
      .join(" ");

  return (
    <figure className="rounded-lg border border-slate-200 bg-white p-3">
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs">
        <span className="font-medium text-slate-900">
          60-day tumor, T cell and drug levels
        </span>
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-slate-600">
          <LegendItem color={COLORS.cancer} label="Cancer" />
          <LegendItem color={COLORS.tcell} label="T cells" />
          <LegendItem color={COLORS.drug} label="Drug (scaled)" dashed />
          <LegendItem color={COLORS.anchor} label="Baseline" dashed />
        </span>
      </figcaption>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        className={`${compact ? "h-44" : "h-52"} w-full select-none`}
        role="img"
        aria-label="Simulated cancer cell, T cell and drug levels over 60 days"
      >
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line
              x1={padL}
              y1={mapY(v)}
              x2={w - padR}
              y2={mapY(v)}
              stroke={COLORS.grid}
              strokeDasharray="2 3"
            />
            <text
              x={padL - 6}
              y={mapY(v) + 3}
              textAnchor="end"
              fill={COLORS.axis}
              fontSize="9"
              fontFamily="var(--font-jetbrains), monospace"
            >
              {Math.round(v * 100)}%
            </text>
          </g>
        ))}

        {[0, 15, 30, 45, 60].map((d) => (
          <text
            key={d}
            x={mapX(d)}
            y={h - 8}
            textAnchor="middle"
            fill={COLORS.axis}
            fontSize="9"
            fontFamily="var(--font-jetbrains), monospace"
          >
            d{d}
          </text>
        ))}

        <line
          x1={mapX(12)}
          y1={padT}
          x2={mapX(12)}
          y2={h - padB}
          stroke={COLORS.day12}
          strokeWidth="1.2"
          strokeDasharray="3 3"
        />
        <text
          x={mapX(12) + 4}
          y={padT + 9}
          fill={COLORS.day12Text}
          fontSize="9"
          fontWeight="bold"
        >
          Day 12 on-treatment biopsy
        </text>

        <path
          d={toPath(baselineTrajectory.time, baselineTrajectory.C, mapY)}
          fill="none"
          stroke={COLORS.cancerFaint}
          strokeWidth="1.5"
          strokeDasharray="4 3"
        />
        <path
          d={toPath(baselineTrajectory.time, baselineTrajectory.T, mapY)}
          fill="none"
          stroke={COLORS.tcellFaint}
          strokeWidth="1.5"
          strokeDasharray="4 3"
        />
        <path
          d={toPath(trajectory.time, trajectory.D, mapDrugY)}
          fill="none"
          stroke={COLORS.drug}
          strokeWidth="1.5"
          strokeDasharray="3 2"
          opacity="0.6"
        />
        <path
          d={toPath(trajectory.time, trajectory.T, mapY)}
          fill="none"
          stroke={COLORS.tcell}
          strokeWidth="2.25"
        />
        <path
          d={toPath(trajectory.time, trajectory.C, mapY)}
          fill="none"
          stroke={COLORS.cancer}
          strokeWidth="2.25"
        />

        <Observed
          x={mapX(12)}
          y={mapY(realOnCancer)}
          color={COLORS.cancer}
          label="Observed cancer"
        />
        <Observed
          x={mapX(12)}
          y={mapY(realOnTcell)}
          color={COLORS.tcell}
          label="Observed T cells"
        />
      </svg>
    </figure>
  );
}

function LegendItem({
  color,
  label,
  dashed = false,
}: {
  color: string;
  label: string;
  dashed?: boolean;
}) {
  return (
    <span className="flex items-center gap-1.5">
      <span
        className="inline-block w-3.5"
        style={{
          borderTop: `2px ${dashed ? "dashed" : "solid"} ${color}`,
        }}
      />
      {label}
    </span>
  );
}

function Observed({
  x,
  y,
  color,
  label,
}: {
  x: number;
  y: number;
  color: string;
  label: string;
}) {
  return (
    <g transform={`translate(${x}, ${y})`}>
      <title>{label}</title>
      <polygon
        points="0,-5 5,0 0,5 -5,0"
        fill={color}
        stroke="#FFFFFF"
        strokeWidth="1.4"
      />
    </g>
  );
}
