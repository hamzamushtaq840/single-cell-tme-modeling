"use client";

import React, { useEffect, useState } from "react";
import {
  OdeTrajectory,
  PatientAnalysis,
  SimulationParams,
  runOdeSimulation,
} from "@/lib/api";

interface Props {
  analysis: PatientAnalysis | null;
}

function buildPolyline(
  times: number[],
  values: number[],
  maxVal: number,
): string {
  const w = 420;
  const h = 195;
  const padL = 34;
  const padR = 12;
  const padT = 14;
  const padB = 24;

  return times
    .map((t, i) => {
      const x = padL + (t / 60) * (w - padL - padR);
      const y =
        h - padB - (Math.min(values[i], maxVal) / maxVal) * (h - padT - padB);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export default function OdeSimulatorPanel({ analysis }: Props) {
  const [sliders, setSliders] = useState<SimulationParams>({
    dose_amount: 1.0,
    dosing_interval_days: 21,
    tcell_kill_rate: 0.22,
    fibroblast_barrier: 0.0,
    k_exp_multiplier: 1.0,
  });
  const [simTraj, setSimTraj] = useState<OdeTrajectory | null>(null);
  const [simulating, setSimulating] = useState(false);

  // Sync baseline fibroblast barrier whenever selected patient changes
  useEffect(() => {
    if (!analysis?.ode_calibration) return;
    const initialBarrier =
      analysis.ode_calibration.initial_state?.fibroblast_barrier ?? 0;
    const defaults: SimulationParams = {
      dose_amount: 1.0,
      dosing_interval_days: 21,
      tcell_kill_rate: 0.22,
      fibroblast_barrier: initialBarrier,
      k_exp_multiplier: 1.0,
    };
    setSliders(defaults);
    setSimTraj(analysis.ode_calibration.trajectory_60d);
  }, [analysis]);

  const triggerSimulation = async (nextParams: SimulationParams) => {
    if (!analysis) return;
    setSliders(nextParams);
    setSimulating(true);
    try {
      const res = await runOdeSimulation(analysis.patient_id, nextParams);
      setSimTraj(res.simulated_trajectory);
    } finally {
      setSimulating(false);
    }
  };

  const applyRescuePreset = () => {
    triggerSimulation({
      dose_amount: 2.0,
      dosing_interval_days: 10,
      tcell_kill_rate: 0.42,
      fibroblast_barrier: 0.0,
      k_exp_multiplier: 2.0,
    });
  };

  if (!analysis?.ode_calibration) {
    return (
      <section className="bg-white border border-stone-200 rounded-lg p-6 flex items-center justify-center text-xs text-stone-400">
        Loading calibrated ODE system...
      </section>
    );
  }

  const baseTraj = analysis.ode_calibration.trajectory_60d;
  const activeTraj = simTraj || baseTraj;

  const baseDay60C = baseTraj.C[baseTraj.C.length - 1];
  const simDay60C = activeTraj.C[activeTraj.C.length - 1];
  const deltaC = simDay60C - baseDay60C;

  return (
    <section className="flex flex-col bg-white border border-stone-200 rounded-lg overflow-hidden">
      <div className="px-4 py-3 border-b border-stone-200 flex items-center justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-wider text-stone-500 font-medium">
            03 / Part 2 Mechanistic ODE Simulator
          </p>
          <h2 className="text-sm font-semibold text-zinc-900">
            60-Day Tumor–Immune Dynamics (dx/dt = S·v)
          </h2>
        </div>
        <button
          onClick={applyRescuePreset}
          className="text-[11px] font-medium px-2.5 py-1 rounded border border-zinc-900 bg-zinc-900 text-white hover:bg-zinc-800 transition-colors"
        >
          Rescue NE Preset
        </button>
      </div>

      <div className="p-4 space-y-4 overflow-y-auto">
        {/* Calibrated Day 12 Fit Summary */}
        <div className="grid grid-cols-3 gap-2 text-center">
          <div className="p-2 rounded bg-stone-50 border border-stone-200">
            <p className="text-[10px] text-stone-500">Calibrated k_exp</p>
            <p className="font-mono text-xs font-semibold tabular-nums mt-0.5">
              {analysis.ode_calibration.calibrated_k_exp.toFixed(4)}
            </p>
          </div>
          <div className="p-2 rounded bg-stone-50 border border-stone-200">
            <p className="text-[10px] text-stone-500">Day 12 T (Obs / Sim)</p>
            <p className="font-mono text-xs font-semibold tabular-nums mt-0.5">
              {(analysis.ode_calibration.day12_comparison.T_obs * 100).toFixed(
                0,
              )}
              % /{" "}
              {(analysis.ode_calibration.day12_comparison.T_sim * 100).toFixed(
                0,
              )}
              %
            </p>
          </div>
          <div className="p-2 rounded bg-stone-50 border border-stone-200">
            <p className="text-[10px] text-stone-500">Day 60 Tumor Δ</p>
            <p
              className={`font-mono text-xs font-semibold tabular-nums mt-0.5 ${
                deltaC <= 0 ? "text-emerald-700" : "text-rose-700"
              }`}
            >
              {deltaC >= 0 ? "+" : ""}
              {(deltaC * 100).toFixed(1)}%
            </p>
          </div>
        </div>

        {/* 60-Day Trajectory SVG Plot */}
        <div className="border border-stone-200 rounded-md p-2.5 bg-[#fafaf9]">
          <div className="flex items-center justify-between text-[11px] mb-1.5 px-1">
            <div className="flex items-center gap-3">
              <span className="inline-flex items-center gap-1 text-red-700 font-medium">
                <span className="w-2.5 h-0.5 bg-red-600 inline-block" /> Cancer
                C(t)
              </span>
              <span className="inline-flex items-center gap-1 text-sky-700 font-medium">
                <span className="w-2.5 h-0.5 bg-sky-600 inline-block" /> T-Cells
                T(t)
              </span>
              <span className="inline-flex items-center gap-1 text-amber-700 font-medium">
                <span className="w-2.5 h-0.5 bg-amber-500 inline-block" /> Drug
                D(t)
              </span>
            </div>
            <span className="text-[10px] text-stone-400">
              {simulating ? "Solving RK45..." : "Dashed = Baseline"}
            </span>
          </div>

          <svg viewBox="0 0 420 195" className="w-full h-[195px]">
            {/* Horizontal grid lines */}
            {[0, 0.25, 0.5, 0.75, 1.0].map((tick) => {
              const y = 171 - tick * 157;
              return (
                <g key={tick}>
                  <line
                    x1="34"
                    y1={y}
                    x2="408"
                    y2={y}
                    stroke="#e7e5e4"
                    strokeWidth="0.75"
                  />
                  <text
                    x="29"
                    y={y + 3}
                    textAnchor="end"
                    fontSize="8.5"
                    fill="#78716c"
                  >
                    {(tick * 100).toFixed(0)}%
                  </text>
                </g>
              );
            })}
            {/* X-axis ticks */}
            {[0, 12, 21, 42, 60].map((day) => {
              const x = 34 + (day / 60) * 374;
              return (
                <text
                  key={day}
                  x={x}
                  y="187"
                  textAnchor="middle"
                  fontSize="8.5"
                  fill="#78716c"
                >
                  d{day}
                </text>
              );
            })}

            {/* Baseline dashed Cancer & T-cell reference */}
            <polyline
              fill="none"
              stroke="#dc2626"
              strokeWidth="1.1"
              strokeDasharray="3 3"
              strokeOpacity="0.4"
              points={buildPolyline(baseTraj.time, baseTraj.C, 1.0)}
            />
            <polyline
              fill="none"
              stroke="#0284c7"
              strokeWidth="1.1"
              strokeDasharray="3 3"
              strokeOpacity="0.4"
              points={buildPolyline(baseTraj.time, baseTraj.T, 1.0)}
            />

            {/* Simulated Drug PK Curve (scaled against max 2.5) */}
            <polyline
              fill="none"
              stroke="#d97706"
              strokeWidth="1.4"
              strokeOpacity="0.75"
              points={buildPolyline(activeTraj.time, activeTraj.D, 2.5)}
            />

            {/* Simulated T-Cell Curve */}
            <polyline
              fill="none"
              stroke="#0284c7"
              strokeWidth="2.2"
              points={buildPolyline(activeTraj.time, activeTraj.T, 1.0)}
            />

            {/* Simulated Cancer Curve */}
            <polyline
              fill="none"
              stroke="#dc2626"
              strokeWidth="2.2"
              points={buildPolyline(activeTraj.time, activeTraj.C, 1.0)}
            />
          </svg>
        </div>

        {/* Interactive Intervention Sliders */}
        <div className="space-y-3 pt-1">
          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-stone-700">Anti-PD-1 Bolus Dose</span>
              <span className="font-mono tabular-nums text-zinc-900">
                {sliders.dose_amount.toFixed(1)}×
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={3}
              step={0.2}
              value={sliders.dose_amount}
              onChange={(e) =>
                triggerSimulation({
                  ...sliders,
                  dose_amount: parseFloat(e.target.value),
                })
              }
              className="w-full accent-zinc-900"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-stone-700">Dosing Interval (τ)</span>
              <span className="font-mono tabular-nums text-zinc-900">
                Every {sliders.dosing_interval_days} days
              </span>
            </div>
            <input
              type="range"
              min={7}
              max={35}
              step={1}
              value={sliders.dosing_interval_days}
              onChange={(e) =>
                triggerSimulation({
                  ...sliders,
                  dosing_interval_days: parseFloat(e.target.value),
                })
              }
              className="w-full accent-zinc-900"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-stone-700">
                Cytotoxic Killing Rate (k_kill)
              </span>
              <span className="font-mono tabular-nums text-zinc-900">
                {sliders.tcell_kill_rate.toFixed(2)} /day
              </span>
            </div>
            <input
              type="range"
              min={0.05}
              max={0.8}
              step={0.02}
              value={sliders.tcell_kill_rate}
              onChange={(e) =>
                triggerSimulation({
                  ...sliders,
                  tcell_kill_rate: parseFloat(e.target.value),
                })
              }
              className="w-full accent-zinc-900"
            />
          </div>

          <div>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-stone-700">Stromal Fibroblast Barrier</span>
              <span className="font-mono tabular-nums text-zinc-900">
                {(sliders.fibroblast_barrier * 100).toFixed(0)}% exclusion
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={0.9}
              step={0.05}
              value={sliders.fibroblast_barrier}
              onChange={(e) =>
                triggerSimulation({
                  ...sliders,
                  fibroblast_barrier: parseFloat(e.target.value),
                })
              }
              className="w-full accent-zinc-900"
            />
          </div>
        </div>
      </div>
    </section>
  );
}
