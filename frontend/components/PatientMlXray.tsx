"use client";

import React from "react";
import { PatientAnalysis, formatFeatureName } from "@/lib/api";

interface Props {
  analysis: PatientAnalysis | null;
  loading: boolean;
}

const CELL_ORDER = [
  "T_cell",
  "Cancer_cell",
  "Myeloid_cell",
  "Fibroblast",
  "B_cell",
  "Endothelial_cell",
  "pDC",
  "Mast_cell",
];

export default function PatientMlXray({ analysis, loading }: Props) {
  if (loading || !analysis) {
    return (
      <section className="bg-white border border-stone-200 rounded-lg p-6 flex items-center justify-center text-xs text-stone-400">
        Loading patient single-cell &amp; SHAP profile...
      </section>
    );
  }

  const prob =
    analysis.responder_probability ??
    (analysis.predicted_label === "E" ? 0.85 : 0.15);
  const probPct = Math.round(prob * 100);

  // Fallback to top Pre->On compositional shifts if SHAP list is empty
  const drivers =
    analysis.shap_drivers.length > 0
      ? analysis.shap_drivers
      : CELL_ORDER.map((cell) => ({
          feature: `${cell}_Delta`,
          shap_value:
            (analysis.on_composition[cell] ?? 0) -
            (analysis.pre_composition[cell] ?? 0),
        }))
          .sort((a, b) => Math.abs(b.shap_value) - Math.abs(a.shap_value))
          .slice(0, 6);

  const maxAbsShap = Math.max(
    ...drivers.map((d) => Math.abs(d.shap_value)),
    0.01,
  );

  return (
    <section className="flex flex-col bg-white border border-stone-200 rounded-lg overflow-hidden">
      <div className="px-4 py-3 border-b border-stone-200 flex items-center justify-between">
        <div>
          <p className="text-[11px] uppercase tracking-wider text-stone-500 font-medium">
            02 / Part 1 ML &amp; SHAP X-Ray
          </p>
          <h2 className="text-sm font-semibold text-zinc-900">
            {analysis.patient_id} · {analysis.BC_type}
          </h2>
        </div>
        <span className="font-mono text-xs px-2 py-0.5 rounded bg-stone-100 text-zinc-800 border border-stone-200">
          True: {analysis.true_label}
        </span>
      </div>

      <div className="p-4 space-y-5 overflow-y-auto">
        {/* Responder Probability Gauge */}
        <div className="p-3.5 rounded-md bg-stone-50 border border-stone-200">
          <div className="flex items-baseline justify-between mb-2">
            <span className="text-xs font-medium text-stone-700">
              Anti-PD-1 Responder Probability
            </span>
            <span className="font-mono text-lg font-semibold tabular-nums text-zinc-900">
              {probPct}%{" "}
              <span className="text-xs font-normal text-stone-500">
                (
                {analysis.predicted_label === "E" ? "Expander" : "Non-Expander"}
                )
              </span>
            </span>
          </div>
          <div className="w-full h-2.5 bg-stone-200 rounded-full overflow-hidden relative">
            <div
              className={`h-full transition-all duration-300 ${
                prob >= 0.5 ? "bg-emerald-700" : "bg-rose-700"
              }`}
              style={{ width: `${probPct}%` }}
            />
          </div>
          {Object.keys(analysis.model_probabilities).length > 0 && (
            <div className="mt-2.5 flex gap-3 text-[11px] text-stone-500 font-mono tabular-nums">
              {Object.entries(analysis.model_probabilities).map(
                ([model, val]) => (
                  <span key={model}>
                    {model.toUpperCase()}: {(val * 100).toFixed(0)}%
                  </span>
                ),
              )}
            </div>
          )}
        </div>

        {/* 8-Cell-Type Pre vs On Bar Chart */}
        <div>
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-xs font-semibold text-zinc-800">
              TME Composition (Pre vs. Day 12 On)
            </h3>
            <div className="flex items-center gap-3 text-[11px] text-stone-500">
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-stone-300 inline-block rounded-xs" />{" "}
                Pre
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="w-2.5 h-2.5 bg-sky-700 inline-block rounded-xs" />{" "}
                On
              </span>
            </div>
          </div>

          <div className="space-y-2">
            {CELL_ORDER.map((cell) => {
              const pre = analysis.pre_composition[cell] ?? 0;
              const on = analysis.on_composition[cell] ?? 0;
              return (
                <div key={cell} className="text-xs">
                  <div className="flex justify-between text-[11px] mb-0.5">
                    <span className="text-stone-700">
                      {cell.replace("_cell", "")}
                    </span>
                    <span className="font-mono text-stone-500 tabular-nums">
                      {(pre * 100).toFixed(1)}% → {(on * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div className="space-y-0.5">
                    <div className="h-1.5 bg-stone-100 rounded-xs overflow-hidden">
                      <div
                        className="h-full bg-stone-400"
                        style={{ width: `${Math.min(pre * 100, 100)}%` }}
                      />
                    </div>
                    <div className="h-1.5 bg-stone-100 rounded-xs overflow-hidden">
                      <div
                        className="h-full bg-sky-700"
                        style={{ width: `${Math.min(on * 100, 100)}%` }}
                      />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Plain-English SHAP Waterfall */}
        <div>
          <h3 className="text-xs font-semibold text-zinc-800 mb-1">
            {analysis.shap_drivers.length > 0
              ? "SHAP Feature Attribution (Why E vs. NE)"
              : "Primary Compositional Shifts (Day 12 − Pre)"}
          </h3>
          <p className="text-[11px] text-stone-500 mb-2.5">
            Green bars push toward clonal expansion (E); crimson bars push
            toward resistance (NE).
          </p>

          <div className="space-y-2">
            {drivers.map((d) => {
              const isPos = d.shap_value >= 0;
              const widthPct = Math.min(
                (Math.abs(d.shap_value) / maxAbsShap) * 48,
                48,
              );
              return (
                <div key={d.feature} className="text-[11px]">
                  <div className="flex justify-between mb-0.5">
                    <span className="text-stone-700 truncate pr-2">
                      {formatFeatureName(d.feature)}
                    </span>
                    <span
                      className={`font-mono tabular-nums ${
                        isPos ? "text-emerald-700" : "text-rose-700"
                      }`}
                    >
                      {isPos ? "+" : ""}
                      {d.shap_value.toFixed(3)}
                    </span>
                  </div>
                  <div className="relative h-2 bg-stone-100 rounded-xs flex items-center">
                    <div className="absolute left-1/2 top-0 bottom-0 w-px bg-stone-300" />
                    {isPos ? (
                      <div
                        className="h-full bg-emerald-600 rounded-r-xs"
                        style={{ marginLeft: "50%", width: `${widthPct}%` }}
                      />
                    ) : (
                      <div
                        className="h-full bg-rose-600 rounded-l-xs"
                        style={{
                          marginLeft: `${50 - widthPct}%`,
                          width: `${widthPct}%`,
                        }}
                      />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </section>
  );
}
