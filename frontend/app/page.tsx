"use client";

import React, { useEffect, useState } from "react";
import CohortExplorer from "@/components/CohortExplorer";
import OdeSimulatorPanel from "@/components/OdeSimulatorPanel";
import PatientMlXray from "@/components/PatientMlXray";
import {
  CohortOverview,
  PatientAnalysis,
  fetchCohortOverview,
  fetchPatientAnalysis,
} from "@/lib/api";

export default function WorkbenchPage() {
  const [cohort, setCohort] = useState<CohortOverview | null>(null);
  const [selectedId, setSelectedId] = useState<string>("BIOKEY_10");
  const [analysis, setAnalysis] = useState<PatientAnalysis | null>(null);
  const [loadingAnalysis, setLoadingAnalysis] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchCohortOverview()
      .then((data) => {
        setCohort(data);
        if (
          data.patients.length > 0 &&
          !data.patients.some((p) => p.patient_id === "BIOKEY_10")
        ) {
          setSelectedId(data.patients[0].patient_id);
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setLoadingAnalysis(true);
    fetchPatientAnalysis(selectedId)
      .then((data) => setAnalysis(data))
      .catch((err) => setError(err.message))
      .finally(() => setLoadingAnalysis(false));
  }, [selectedId]);

  return (
    <div className="min-h-screen flex flex-col">
      {/* Minimal Scientific Header */}
      <header className="bg-white border-b border-stone-200 px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-base font-semibold tracking-tight text-zinc-900">
              BIOKEY Breast Cancer TME Workbench
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-stone-100 text-stone-600 border border-stone-200">
              Bassez et al. · n = {cohort?.total_patients ?? 42}
            </span>
          </div>
          <p className="text-xs text-stone-500 mt-0.5">
            Part 1 Single-Cell Responder ML &amp; Part 2 Mechanistic
            Tumor–Immune ODE Engine
          </p>
        </div>

        <div className="flex items-center gap-4 text-xs text-stone-600 font-mono tabular-nums">
          <span>3-State ODE: [C, T, D]</span>
          <span className="text-stone-300">|</span>
          <span>Selected: {selectedId}</span>
        </div>
      </header>

      {error && (
        <div className="mx-6 mt-4 p-3 rounded border border-rose-200 bg-rose-50 text-xs text-rose-800">
          Backend connection error ({error}). Ensure FastAPI is running on port
          8000.
        </div>
      )}

      {/* 3-Panel Grid */}
      <main className="flex-1 p-5 grid grid-cols-1 lg:grid-cols-12 gap-4 max-w-[1600px] w-full mx-auto">
        <div className="lg:col-span-4 flex flex-col">
          <CohortExplorer
            patients={cohort?.patients ?? []}
            atlasCells={cohort?.single_cell_atlas ?? []}
            patientCells={analysis?.patient_umap_cells ?? []}
            selectedId={selectedId}
            onSelectPatient={setSelectedId}
          />
        </div>

        <div className="lg:col-span-4 flex flex-col">
          <PatientMlXray analysis={analysis} loading={loadingAnalysis} />
        </div>

        <div className="lg:col-span-4 flex flex-col">
          <OdeSimulatorPanel analysis={analysis} />
        </div>
      </main>
    </div>
  );
}
