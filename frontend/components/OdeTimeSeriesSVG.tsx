"use client";

import React from "react";
import { OdeTrajectory } from "@/lib/api";

interface Props {
  trajectory: OdeTrajectory;
  baselineTrajectory: OdeTrajectory;
  realOnCancer: number;
  realOnTcell: number;
  compact?: boolean;
}

export default function OdeTimeSeriesSVG({
  trajectory,
  baselineTrajectory,
  realOnCancer,
  realOnTcell,
  compact = false,
}: Props) {
  const w = 440;
  const h = compact ? 195 : 230;
  const padL = 38;
  const padR = 14;
  const padT = 18;
  const padB = 28;
  const pw = w - padL - padR;
  const ph = h - padT - padB;

  const mapX = (day: number) => padL + (day / 60) * pw;
  const mapY = (val: number) => padT + (1 - Math.min(1.0, val / 1.0)) * ph;
  const mapDrugY = (d: number) => padT + (1 - Math.min(1.0, d / 3.0)) * ph;

  const toPath = (
    times: number[],
    vals: number[],
    yFn: (v: number) => number,
  ) =>
    times
      .map(
        (day, i) =>
          `${i === 0 ? "M" : "L"} ${mapX(day).toFixed(1)} ${yFn(vals[i]).toFixed(1)}`,
      )
      .join(" ");

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3">
      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
        <span className="font-bold text-slate-800">
          60-Day Tumor–Immune–PK Trajectory
        </span>
        <div className="flex flex-wrap items-center gap-2.5 text-[10px] font-medium">
          <span className="flex items-center gap-1 text-rose-700">
            <span className="h-2 w-2 rounded-full bg-rose-600" /> Cancer C(t)
          </span>
          <span className="flex items-center gap-1 text-emerald-700">
            <span className="h-2 w-2 rounded-full bg-emerald-600" /> T-Cells
            T(t)
          </span>
          <span className="flex items-center gap-1 text-indigo-700">
            <span className="h-0.5 w-3 bg-indigo-600" /> Drug D(t)
          </span>
          <span className="flex items-center gap-1 text-slate-500">
            <span className="h-0.5 w-3 border-t border-dashed border-slate-400" />{" "}
            Baseline
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${w} ${h}`}
        className={`${compact ? "h-44" : "h-52"} w-full select-none`}
      >
        {[0, 0.25, 0.5, 0.75, 1.0].map((v) => (
          <g key={v}>
            <line
              x1={padL}
              y1={mapY(v)}
              x2={w - padR}
              y2={mapY(v)}
              stroke="#E2E8F0"
              strokeDasharray="2 2"
            />
            <text
              x={padL - 6}
              y={mapY(v) + 3}
              textAnchor="end"
              fill="#64748B"
              fontSize="9"
              fontFamily="monospace"
            >
              {(v * 100).toFixed(0)}%
            </text>
          </g>
        ))}

        <line
          x1={mapX(12)}
          y1={padT}
          x2={mapX(12)}
          y2={h - padB}
          stroke="#D97706"
          strokeWidth="1.2"
          strokeDasharray="3 3"
        />
        <text
          x={mapX(12) + 4}
          y={padT + 9}
          fill="#B45309"
          fontSize="8.5"
          fontWeight="bold"
        >
          Day 12 On-Biopsy Anchor
        </text>

        {[0, 15, 30, 45, 60].map((d) => (
          <text
            key={d}
            x={mapX(d)}
            y={h - 8}
            textAnchor="middle"
            fill="#64748B"
            fontSize="9"
            fontFamily="monospace"
          >
            d{d}
          </text>
        ))}

        <path
          d={toPath(baselineTrajectory.time, baselineTrajectory.C, mapY)}
          fill="none"
          stroke="#FDA4AF"
          strokeWidth="1.5"
          strokeDasharray="4 3"
        />
        <path
          d={toPath(baselineTrajectory.time, baselineTrajectory.T, mapY)}
          fill="none"
          stroke="#6EE7B7"
          strokeWidth="1.5"
          strokeDasharray="4 3"
        />
        <path
          d={toPath(trajectory.time, trajectory.D, mapDrugY)}
          fill="none"
          stroke="#4F46E5"
          strokeWidth="1.5"
          strokeDasharray="3 2"
          opacity="0.7"
        />
        <path
          d={toPath(trajectory.time, trajectory.T, mapY)}
          fill="none"
          stroke="#059669"
          strokeWidth="2.5"
        />
        <path
          d={toPath(trajectory.time, trajectory.C, mapY)}
          fill="none"
          stroke="#E11D48"
          strokeWidth="2.5"
        />

        <g transform={`translate(${mapX(12)}, ${mapY(realOnCancer)})`}>
          <polygon
            points="0,-5 5,0 0,5 -5,0"
            fill="#E11D48"
            stroke="#FFFFFF"
            strokeWidth="1.4"
          />
        </g>
        <g transform={`translate(${mapX(12)}, ${mapY(realOnTcell)})`}>
          <polygon
            points="0,-5 5,0 0,5 -5,0"
            fill="#059669"
            stroke="#FFFFFF"
            strokeWidth="1.4"
          />
        </g>
      </svg>
    </div>
  );
}
