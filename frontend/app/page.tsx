"use client";

import OdeTimeSeriesSVG from "@/components/OdeTimeSeriesSVG";
import SingleCellUmapCanvas from "@/components/SingleCellUmapCanvas";
import {
  CELL_TYPES,
  CohortOverview,
  OdeTrajectory,
  PatientAnalysis,
  SimulationParams,
  fetchCohortOverview,
  fetchPatientAnalysis,
  runOdeSimulation,
} from "@/lib/api";
import {
  CheckCircle2,
  Dna,
  HelpCircle,
  RotateCcw,
  Search,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Users,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

const MODEL_META: Record<
  string,
  { defaultAuc: number; defaultPr: number; tag: string }
> = {
  "Ensemble CV": {
    defaultAuc: 0.77,
    defaultPr: 0.73,
    tag: "Soft-Voting Out-of-Fold (5-Fold CV)",
  },
  "L1 Logistic Regression": {
    defaultAuc: 0.75,
    defaultPr: 0.71,
    tag: "Sparse L1 Biomarker Baseline",
  },
  "Random Forest": {
    defaultAuc: 0.8,
    defaultPr: 0.78,
    tag: "Non-Linear Interaction Trees",
  },
  "Regularized PyTorch MLP": {
    defaultAuc: 0.76,
    defaultPr: 0.71,
    tag: "1-Hidden Layer • Dropout • L2",
  },
};

function OutcomeBadge({ label }: { label: string }) {
  if (label === "E") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 ring-1 ring-inset ring-emerald-600/25">
        <CheckCircle2 className="h-3 w-3 text-emerald-600" /> E (Responder)
      </span>
    );
  }
  if (label === "NE") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 ring-1 ring-inset ring-rose-600/25">
        <XCircle className="h-3 w-3 text-rose-600" /> NE (Non-Resp)
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800 ring-1 ring-inset ring-amber-600/25">
      <HelpCircle className="h-3 w-3 text-amber-600" /> Unlabeled
    </span>
  );
}

function SubtypeTag({ subtype }: { subtype: string }) {
  const styles: Record<string, string> = {
    TNBC: "bg-purple-50 text-purple-700 ring-purple-600/20",
    "HER2+": "bg-sky-50 text-sky-700 ring-sky-600/20",
    "ER+": "bg-slate-100 text-slate-700 ring-slate-500/20",
  };
  return (
    <span
      className={`inline-flex items-center rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold ring-1 ring-inset ${
        styles[subtype] || styles["ER+"]
      }`}
    >
      {subtype}
    </span>
  );
}

function cohortNum(id: string): number {
  const m = id.match(/(\d+)$/);
  return m ? parseInt(m[1], 10) : 9999;
}

export default function ImmunoTwinStudio() {
  const [cohort, setCohort] = useState<CohortOverview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [umapPatientId, setUmapPatientId] = useState<string>("SYNTH_01");
  const [umapTimepoint, setUmapTimepoint] = useState<"Both" | "Pre" | "On">(
    "Both",
  );
  const [subtypeFilter, setSubtypeFilter] = useState<string>("All");
  const [labelFilter, setLabelFilter] = useState<string>("All");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const [selectedModel, setSelectedModel] = useState<string>("Ensemble CV");

  const [odePatientId, setOdePatientId] = useState<string>("SYNTH_03");
  const [odeAnalysis, setOdeAnalysis] = useState<PatientAnalysis | null>(null);
  const [sliders, setSliders] = useState<SimulationParams>({
    dose_amount: 1.0,
    dosing_interval_days: 21,
    tcell_kill_rate: 0.22,
    fibroblast_barrier: 0.0,
    k_exp_multiplier: 1.0,
  });
  const [liveTrajectory, setLiveTrajectory] = useState<OdeTrajectory | null>(
    null,
  );
  const [simulating, setSimulating] = useState<boolean>(false);
  const simTimeoutRef = useRef<NodeJS.Timeout | null>(null);

  useEffect(() => {
    fetchCohortOverview()
      .then((data) => {
        setCohort(data);
        if (data.patients.length > 0) {
          if (!data.patients.some((p) => p.patient_id === umapPatientId)) {
            setUmapPatientId(data.patients[0].patient_id);
          }
          if (!data.patients.some((p) => p.patient_id === odePatientId)) {
            setOdePatientId(
              data.patients[Math.min(2, data.patients.length - 1)].patient_id,
            );
          }
        }
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!odePatientId) return;
    fetchPatientAnalysis(odePatientId)
      .then((data) => {
        setOdeAnalysis(data);
        const barrier =
          data.ode_calibration?.initial_state?.fibroblast_barrier ?? 0;
        const patientKill = data.ode_calibration?.initial_state?.k_kill ?? 0.22;
        setSliders({
          dose_amount: 1.0,
          dosing_interval_days: 21,
          tcell_kill_rate: patientKill,
          fibroblast_barrier: barrier,
          k_exp_multiplier: 1.0,
        });
        setLiveTrajectory(data.ode_calibration?.trajectory_60d ?? null);
      })
      .catch((err) => setError(err.message));
  }, [odePatientId]);

  const updateSliders = (next: SimulationParams) => {
    setSliders(next);
    if (!odePatientId) return;
    if (simTimeoutRef.current) clearTimeout(simTimeoutRef.current);
    simTimeoutRef.current = setTimeout(async () => {
      setSimulating(true);
      try {
        const res = await runOdeSimulation(odePatientId, next);
        setLiveTrajectory(res.simulated_trajectory);
      } finally {
        setSimulating(false);
      }
    }, 90);
  };

  const patients = useMemo(() => {
    const raw = cohort?.patients ?? [];
    return [...raw].sort(
      (a, b) => cohortNum(a.patient_id) - cohortNum(b.patient_id),
    );
  }, [cohort]);

  const umapPatient = useMemo(
    () => patients.find((p) => p.patient_id === umapPatientId) || patients[0],
    [patients, umapPatientId],
  );

  const filteredPatients = useMemo(() => {
    return patients.filter((p) => {
      const matchSub = subtypeFilter === "All" || p.BC_type === subtypeFilter;
      const matchLbl = labelFilter === "All" || p.true_label === labelFilter;
      const matchQuery =
        !searchQuery.trim() ||
        p.patient_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
        p.BC_type.toLowerCase().includes(searchQuery.toLowerCase());
      return matchSub && matchLbl && matchQuery;
    });
  }, [patients, subtypeFilter, labelFilter, searchQuery]);

  const handleResetStandard = () => {
    const barrier =
      odeAnalysis?.ode_calibration?.initial_state?.fibroblast_barrier ?? 0;
    const patientKill =
      odeAnalysis?.ode_calibration?.initial_state?.k_kill ?? 0.22;
    updateSliders({
      dose_amount: 1.0,
      dosing_interval_days: 21,
      tcell_kill_rate: patientKill,
      fibroblast_barrier: barrier,
      k_exp_multiplier: 1.0,
    });
  };

  const handleComboRescue = () => {
    updateSliders({
      dose_amount: 1.8,
      dosing_interval_days: 12,
      tcell_kill_rate: 0.55,
      fibroblast_barrier: 0.02,
      k_exp_multiplier: 2.0,
    });
  };

  const baseTraj = odeAnalysis?.ode_calibration?.trajectory_60d;
  const activeTraj = liveTrajectory || baseTraj;

  const day0C =
    activeTraj?.C?.[0] ??
    odeAnalysis?.ode_calibration?.initial_state?.C0 ??
    0.3;
  const day60C = activeTraj?.C?.[activeTraj.C.length - 1] ?? day0C;
  const baseDay60C = baseTraj?.C?.[baseTraj.C.length - 1] ?? day0C;

  const tumorDeltaPct = Number(
    (((day60C - day0C) / (day0C || 1e-4)) * 100).toFixed(1),
  );
  const baselineDeltaPct = Number(
    (((baseDay60C - day0C) / (day0C || 1e-4)) * 100).toFixed(1),
  );
  const isTumorControlled = tumorDeltaPct <= -30;

  const modelMeta = MODEL_META[selectedModel] || MODEL_META["Ensemble CV"];
  const modelMetric = cohort?.model_metrics?.[selectedModel];
  const liveRocAuc = modelMetric?.roc_auc ?? modelMeta.defaultAuc;
  const livePrAuc = modelMetric?.pr_auc ?? modelMeta.defaultPr;
  const liveBalAcc = modelMetric?.balanced_acc ?? 0.72;
  const liveF1 = modelMetric?.f1 ?? 0.64;
  const globalShapList = cohort?.global_shap?.[selectedModel] ?? [];

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 font-sans selection:bg-indigo-500/15">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex min-h-14 max-w-[1600px] items-center justify-between gap-4 px-4 py-2 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
              <Dna className="h-4 w-4" />
            </div>
            <div className="flex min-w-0 flex-col lg:flex-row lg:items-center lg:gap-3">
              <h1 className="truncate text-sm font-bold tracking-tight text-slate-900 sm:text-base">
                SingleCellTME Modeling
              </h1>
              <span className="hidden h-4 w-px bg-slate-200 lg:block" />
              <p className="truncate text-xs text-slate-500">
                Synthetic Cohort ODE &amp; ML Sandbox (Methodology inspired by
                Bassez et al., 2021)
              </p>
            </div>
          </div>

          <div className="hidden shrink-0 items-center gap-2 text-xs text-slate-500 md:flex">
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                error
                  ? "bg-rose-500"
                  : cohort
                    ? "bg-emerald-500"
                    : "bg-slate-300"
              }`}
            />
            <span className="font-mono font-medium">
              Synthetic Demo • {cohort?.total_patients ?? 42} Profiles • Live
              FastAPI
            </span>
          </div>
        </div>
      </header>

      <div className="mx-auto max-w-[1600px] px-4 pt-3 sm:px-6">
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-2 text-xs text-amber-900">
          Public web profiles are synthetic simulations for interactive
          demonstration; no third-party clinical patient records are
          redistributed here.
        </div>
      </div>

      {error && (
        <div className="mx-auto max-w-[1600px] px-4 pt-3 sm:px-6">
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-800">
            Backend API Error: {error} — Make sure FastAPI is running on port
            8000.
          </div>
        </div>
      )}

      <main className="mx-auto max-w-[1600px] space-y-6 p-4 sm:p-6">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 pb-8 shadow-xs">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-sm font-extrabold tracking-wider text-slate-900 uppercase">
                1. Single-Cell UMAP Map — Viewing {umapPatientId}
              </h2>
              <p className="text-xs text-slate-500">
                Highlighted cells belong to {umapPatientId}, all other synthetic
                cohort cells are shown in gray
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 p-1.5">
                <span className="px-2 text-sm font-bold text-slate-700">
                  Biopsy Timepoint:
                </span>
                {(["Both", "Pre", "On"] as const).map((tp) => (
                  <button
                    key={tp}
                    onClick={() => setUmapTimepoint(tp)}
                    className={`rounded-lg px-4 py-2 font-mono text-sm font-bold transition ${
                      umapTimepoint === tp
                        ? "bg-indigo-600 text-white shadow-xs"
                        : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    {tp}
                  </button>
                ))}
              </div>

              {umapPatient && (
                <div className="flex items-center gap-2">
                  <SubtypeTag subtype={umapPatient.BC_type} />
                  <OutcomeBadge label={umapPatient.true_label} />
                </div>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="lg:col-span-7">
              <SingleCellUmapCanvas
                atlasCells={cohort?.single_cell_atlas ?? []}
                selectedPatientId={umapPatientId}
                timepointFilter={umapTimepoint}
                height={400}
              />

              <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-slate-100 bg-slate-50 px-3 py-2">
                {CELL_TYPES.map((ct) => (
                  <div
                    key={ct.key}
                    className="flex items-center gap-1.5 text-xs font-medium text-slate-700"
                  >
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{ backgroundColor: ct.color }}
                    />
                    {ct.short}
                  </div>
                ))}
              </div>
            </div>

            <div className="relative lg:col-span-5">
              <div className="flex flex-col lg:absolute lg:inset-0">
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Users className="h-4 w-4 text-slate-700" />
                    <h3 className="text-xs font-bold text-slate-800 uppercase">
                      42-Profile Synthetic Cohort List
                    </h3>
                  </div>
                  <span className="font-mono text-xs text-slate-500">
                    {filteredPatients.length} / {patients.length} shown
                  </span>
                </div>

                <div className="mb-2.5 space-y-2 rounded-xl border border-slate-200 bg-slate-50 p-2.5">
                  <div className="relative">
                    <Search className="absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-400" />
                    <input
                      type="text"
                      placeholder="Search SYNTH_01, TNBC..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pr-3 pl-8 text-xs text-slate-800 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none"
                    />
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {["All", "E", "NE", "Unlabeled"].map((lbl) => (
                      <button
                        key={lbl}
                        onClick={() => setLabelFilter(lbl)}
                        className={`rounded-md px-2 py-1 text-[11px] font-semibold transition ${
                          labelFilter === lbl
                            ? "bg-slate-900 text-white"
                            : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100"
                        }`}
                      >
                        {lbl}
                      </button>
                    ))}
                    <span className="mx-1 text-slate-300">|</span>
                    {["All", "TNBC", "HER2+", "ER+"].map((st) => (
                      <button
                        key={st}
                        onClick={() => setSubtypeFilter(st)}
                        className={`rounded-md px-2 py-1 text-[11px] font-semibold transition ${
                          subtypeFilter === st
                            ? "bg-indigo-600 text-white"
                            : "bg-white text-slate-600 ring-1 ring-slate-200 hover:bg-slate-100"
                        }`}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="h-76.25 space-y-1.5 overflow-y-auto pr-1 lg:h-auto lg:min-h-0 lg:flex-1">
                  {filteredPatients.map((p) => {
                    const isSel = p.patient_id === umapPatientId;
                    const tPre = Math.round(
                      (p.pre_composition["T_cell"] ?? 0) * 100,
                    );
                    const tOn = Math.round(
                      (p.on_composition["T_cell"] ?? 0) * 100,
                    );
                    const diff = tOn - tPre;
                    return (
                      <button
                        key={p.patient_id}
                        onClick={() => setUmapPatientId(p.patient_id)}
                        className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left transition ${
                          isSel
                            ? "border-indigo-600 bg-indigo-50/70 shadow-2xs"
                            : "border-slate-200/80 bg-white hover:border-slate-300 hover:bg-slate-50"
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-bold text-slate-900">
                            {p.patient_id}
                          </span>
                          <SubtypeTag subtype={p.BC_type} />
                          <OutcomeBadge label={p.true_label} />
                        </div>
                        <div className="flex items-center gap-2 font-mono text-xs">
                          <span className="text-slate-600">
                            T: {tPre}%→{tOn}%
                          </span>
                          <span
                            className={`font-bold ${
                              diff >= 0 ? "text-emerald-600" : "text-rose-600"
                            }`}
                          >
                            {diff >= 0 ? `+${diff}%` : `${diff}%`}
                          </span>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </div>
        </section>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
            <div className="border-b border-slate-100 pb-3">
              <h2 className="text-sm font-extrabold tracking-wider text-slate-900 uppercase">
                2. ML Models &amp; Their Top SHAP Biomarkers
              </h2>
              <p className="text-xs text-slate-500">
                Cohort-level validation &amp; SHAP feature importance summary
              </p>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              {Object.keys(MODEL_META).map((m) => {
                const active = selectedModel === m;
                const auc =
                  cohort?.model_metrics?.[m]?.roc_auc ??
                  MODEL_META[m].defaultAuc;
                return (
                  <button
                    key={m}
                    onClick={() => setSelectedModel(m)}
                    className={`rounded-xl border px-4 py-3.5 text-left transition ${
                      active
                        ? "border-slate-900 bg-slate-900 text-white shadow-sm"
                        : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-slate-100"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-sm font-bold">{m}</span>
                      <span
                        className={`shrink-0 font-mono text-[11px] font-semibold ${
                          active ? "text-indigo-300" : "text-slate-500"
                        }`}
                      >
                        AUC {auc.toFixed(2)}
                      </span>
                    </div>
                    <div
                      className={`mt-1 text-xs ${
                        active ? "text-slate-300" : "text-slate-500"
                      }`}
                    >
                      {MODEL_META[m].tag}
                    </div>
                  </button>
                );
              })}
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="text-xs font-semibold text-slate-500">
                {selectedModel} ({modelMeta.tag})
              </div>
              <div className="mt-2.5 grid grid-cols-2 gap-2.5 font-mono">
                <div className="rounded-lg bg-slate-200 px-3 py-1.5 text-slate-700">
                  <div className="text-[10px] uppercase text-slate-500">
                    ROC-AUC
                  </div>
                  <div className="text-base font-extrabold text-slate-900">
                    {liveRocAuc.toFixed(2)}
                  </div>
                </div>
                <div className="rounded-lg bg-slate-200 px-3 py-1.5 text-slate-700">
                  <div className="text-[10px] uppercase text-slate-500">
                    PR-AUC
                  </div>
                  <div className="text-base font-extrabold text-slate-900">
                    {livePrAuc.toFixed(2)}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-slate-700">
                  <div className="text-[10px] uppercase text-slate-400">
                    Bal. Acc
                  </div>
                  <div className="text-base font-extrabold text-slate-900">
                    {(liveBalAcc * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-slate-700">
                  <div className="text-[10px] uppercase text-slate-400">
                    F1 Score
                  </div>
                  <div className="text-base font-extrabold text-slate-900">
                    {liveF1.toFixed(2)}
                  </div>
                </div>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 p-4">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-xs font-bold text-slate-800 uppercase">
                  Global Biomarker Importance ({selectedModel})
                </h3>
                <span className="font-mono text-[10px] text-slate-500">
                  Mean |SHAP| Impact →
                </span>
              </div>
              <div className="space-y-3">
                {globalShapList.slice(0, 8).map((item) => {
                  const maxVal = globalShapList[0]?.mean_abs_shap || 0.15;
                  const barW = Math.min(
                    100,
                    Math.round((item.mean_abs_shap / maxVal) * 100),
                  );
                  return (
                    <div key={item.feature}>
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-slate-800">
                          {item.feature}
                        </span>
                        <strong className="font-mono text-[11px] text-indigo-600">
                          {item.mean_abs_shap.toFixed(4)}
                        </strong>
                      </div>
                      <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-2.5 rounded-full bg-indigo-600 transition-all duration-300"
                          style={{ width: `${barW}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </section>

          {odeAnalysis && baseTraj && activeTraj && (
            <section className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-6">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-sm font-extrabold tracking-wider text-slate-900 uppercase">
                      3. Treatment Response Simulator
                    </h2>
                    <span className="inline-flex items-center rounded-full bg-amber-50 px-2.5 py-0.5 font-mono text-[11px] font-bold tracking-wide text-amber-800 uppercase ring-1 ring-inset ring-amber-600/25">
                      Synthetic Sandbox
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    Interactive ODE model testing dosing changes on synthetic
                    cohort profiles • T-cell growth rate (
                    <code className="font-mono text-slate-700">
                      k_exp ={" "}
                      {odeAnalysis.ode_calibration.calibrated_k_exp.toFixed(2)}
                    </code>
                    ){simulating ? " • Updating..." : ""}
                  </p>
                </div>

                <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5">
                  <span className="text-xs font-semibold text-slate-500">
                    ODE Profile:
                  </span>
                  <select
                    value={odePatientId}
                    onChange={(e) => setOdePatientId(e.target.value)}
                    className="bg-transparent font-mono text-xs font-bold text-slate-900 focus:outline-none"
                  >
                    {patients.map((p) => (
                      <option key={p.patient_id} value={p.patient_id}>
                        {p.patient_id} [{p.true_label} • {p.BC_type}]
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">
                    Baseline Tumor Change (Day 60)
                  </div>
                  <div className="mt-0.5 font-mono text-base font-extrabold text-slate-700">
                    {baselineDeltaPct > 0
                      ? `+${baselineDeltaPct}%`
                      : `${baselineDeltaPct}%`}
                  </div>
                </div>
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <div className="text-[11px] font-semibold text-slate-500">
                    Simulated Tumor Change (Day 60)
                  </div>
                  <div
                    className={`mt-0.5 flex items-center gap-1 font-mono text-base font-extrabold ${
                      tumorDeltaPct <= 0 ? "text-emerald-600" : "text-rose-600"
                    }`}
                  >
                    {tumorDeltaPct <= 0 ? (
                      <TrendingDown className="h-4 w-4" />
                    ) : (
                      <TrendingUp className="h-4 w-4" />
                    )}
                    {tumorDeltaPct > 0
                      ? `+${tumorDeltaPct}%`
                      : `${tumorDeltaPct}%`}
                  </div>
                </div>
                <div className="flex items-center justify-center rounded-xl border border-slate-200 bg-slate-50 p-3">
                  <span
                    className={`inline-flex rounded-full px-2.5 py-1 text-center text-xs font-bold ring-1 ring-inset ${
                      isTumorControlled
                        ? "bg-emerald-50 text-emerald-700 ring-emerald-600/25"
                        : "bg-rose-50 text-rose-700 ring-rose-600/25"
                    }`}
                  >
                    {isTumorControlled ? "Tumor Clearance" : "Immune Escape"}
                  </span>
                </div>
              </div>

              <OdeTimeSeriesSVG
                trajectory={activeTraj}
                baselineTrajectory={baseTraj}
                realOnCancer={
                  odeAnalysis.ode_calibration.day12_comparison.C_obs
                }
                realOnTcell={odeAnalysis.ode_calibration.day12_comparison.T_obs}
              />

              <div className="flex flex-wrap gap-2">
                <button
                  onClick={handleResetStandard}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  Reset to Standard (21d)
                </button>
                <button
                  onClick={handleComboRescue}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-3 py-2 text-xs font-bold text-white shadow-xs transition hover:bg-indigo-700"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Test High-Dose + Anti-Fibrotic
                </button>
              </div>

              <div className="space-y-4 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs">
                <div className="w-full">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-700">
                      Anti-PD-1 Bolus Dose
                    </span>
                    <span className="font-mono font-bold text-indigo-700">
                      {Math.round(sliders.dose_amount * 200)} mg (
                      {sliders.dose_amount.toFixed(1)}×)
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0.2}
                    max={2.5}
                    step={0.1}
                    value={sliders.dose_amount}
                    onChange={(e) =>
                      updateSliders({
                        ...sliders,
                        dose_amount: Number(e.target.value),
                      })
                    }
                    className="mt-2 h-2 w-full cursor-pointer accent-indigo-600"
                  />
                </div>

                <div className="w-full">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-700">
                      Dosing Interval (τ)
                    </span>
                    <span className="font-mono font-bold text-indigo-700">
                      Every {sliders.dosing_interval_days} days
                    </span>
                  </div>
                  <input
                    type="range"
                    min={7}
                    max={28}
                    step={1}
                    value={sliders.dosing_interval_days}
                    onChange={(e) =>
                      updateSliders({
                        ...sliders,
                        dosing_interval_days: Number(e.target.value),
                      })
                    }
                    className="mt-2 h-2 w-full cursor-pointer accent-indigo-600"
                  />
                </div>

                <div className="w-full">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-700">
                      T-Cell Lysis Rate (k_kill)
                    </span>
                    <span className="font-mono font-bold text-emerald-700">
                      {sliders.tcell_kill_rate.toFixed(2)} day⁻¹
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0.05}
                    max={1.0}
                    step={0.02}
                    value={sliders.tcell_kill_rate}
                    onChange={(e) =>
                      updateSliders({
                        ...sliders,
                        tcell_kill_rate: Number(e.target.value),
                      })
                    }
                    className="mt-2 h-2 w-full cursor-pointer accent-emerald-600"
                  />
                </div>

                <div className="w-full">
                  <div className="flex justify-between">
                    <span className="font-semibold text-slate-700">
                      Fibroblast Barrier (F)
                    </span>
                    <span className="font-mono font-bold text-amber-700">
                      {(sliders.fibroblast_barrier * 100).toFixed(0)}%
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0.0}
                    max={0.85}
                    step={0.02}
                    value={sliders.fibroblast_barrier}
                    onChange={(e) =>
                      updateSliders({
                        ...sliders,
                        fibroblast_barrier: Number(e.target.value),
                      })
                    }
                    className="mt-2 h-2 w-full cursor-pointer accent-amber-600"
                  />
                </div>
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
