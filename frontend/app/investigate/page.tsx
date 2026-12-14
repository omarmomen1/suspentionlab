"use client";

import { buildQCarPayload, DEFAULT_QCAR_PARAMS } from "../../lib/qcarParams";
import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { ArrowLeft, ArrowRight, AlertCircle, RefreshCw, Sparkles } from "lucide-react";
import NextStepLink from "../../components/NextStepLink";
import { useWorkspace } from "../../contexts/WorkspaceContext";
import ApprovalState from "../../components/engineering/ApprovalState";
import StudioShell from "../../components/studio/StudioShell";
import PanelChips from "../../components/studio/PanelChips";
import StudioCard from "../../components/studio/StudioCard";
import { useStudioLayers } from "../../components/studio/useStudioLayers";
import { cockpitNumberIds, panelClassName, panelVisibility } from "../../components/studio/viewMode";
import type { CockpitNumber } from "../../components/studio/StudioShell";
import VerdictRail from "../../components/v2/VerdictRail";
import { BTN, BTN_PRIMARY, Callout, DataTable, Group, KV, PanelFrame, ParamSlider, Tag } from "../../components/workflow/parts";
import { INVESTIGATE_INVENTORY, INVESTIGATE_NUMBERS, INVESTIGATE_PANELS } from "./inventory";
import {
  SimulationApi,
  DigitalTwinApi,
  SetupProposalResponse,
  QuestionsApi,
  EngineeringQuestionRecord,
  formatApiError,
} from "../../lib/api_client";

/**
 * POST /api/v1/simulate returns a JobResponse wrapper ({job_id, status, result, error}),
 * not a bare QuarterCarResponse. Resolve it: unwrap a completed job's result, poll a
 * queued job to completion, and throw the backend error on failure - so the page never
 * reads physics fields off the job envelope (silent undefined) or fabricates values.
 */
async function runQuarterCarResolved(params: {
  m_s?: number; k_s?: number; c?: number; k_t?: number; duration?: number; dt?: number;
}): Promise<any> {
  // POST /api/v1/simulate requires {params, profile}. Build it the way the quarter-car page does, from the
  // standard defaults with only the overrides this page chooses (a flat body was rejected with 422).
  const { dt: _dt, duration, ...mech } = params;
  const payload = buildQCarPayload({ ...DEFAULT_QCAR_PARAMS, ...mech, ...(duration != null ? { duration } : {}) });
  const res: any = await SimulationApi.runQuarterCar(payload as any);
  if (res && typeof res === "object" && "job_id" in res && ("status" in res || "result" in res)) {
    const failed = (s?: string) => !!s && (s.startsWith("FAILED") || s === "CANCELED");
    const done = (s?: string) => !!s && s.startsWith("COMPLETED");
    if (done(res.status)) {
      if (!res.result) throw new Error(res.error || "Simulation completed without a result payload");
      return res.result;
    }
    if (failed(res.status)) throw new Error(res.error || `Simulation job ${res.status}`);
    // PENDING / RUNNING: poll the job to completion (max ~45 s)
    const deadline = Date.now() + 45000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1200));
      const st = await SimulationApi.getJobStatus(res.job_id);
      if (done(st.status)) {
        if (!st.result) throw new Error(st.error || "Simulation completed without a result payload");
        return st.result;
      }
      if (failed(st.status)) throw new Error(st.error || `Simulation job ${st.status}`);
    }
    throw new Error("Simulation job did not complete within 45 s");
  }
  return res;
}

function InvestigateContent() {
  const searchParams = useSearchParams();
  // No default question id: the page asks for a question only when the URL names one.
  const qId = searchParams.get("id");
  const {
    vehicle,
    setup,
    track,
    simulation,
    modelVersion,
    sessionName,
    telemetry,
    activeProposalId,
    setActiveProposalId,
    setActiveInvestigationId,
    setActiveQuestionId,
  } = useWorkspace();

  // Question state from backend
  const [question, setQuestion] = useState<EngineeringQuestionRecord | null>(null);
  const [questionLoading, setQuestionLoading] = useState(true);
  const [questionError, setQuestionError] = useState<string | null>(null);
  const [questionList, setQuestionList] = useState<EngineeringQuestionRecord[]>([]);
  const [listLoading, setListLoading] = useState(false);

  // Investigation Workflow Stages
  const [activeStage, setActiveStage] = useState<"WHAT" | "WHY" | "EVIDENCE" | "TEST">("WHAT");

  // Candidate Setup Experiment State
  const [rearLsc, setRearLsc] = useState<number>(2670); // Baseline 2800 Ns/m (-4.6%)
  const [rearSpring, setRearSpring] = useState<number>(37200); // Baseline 38000 N/m (-2.1%)
  const [frontRh, setFrontRh] = useState<number>(27); // Baseline 28 mm (-1.0mm)

  // Simulation execution state
  const [simResult, setSimResult] = useState<any | null>(null);
  const [simError, setSimError] = useState<string | null>(null);
  const [proposalStatus, setProposalStatus] = useState<"PROPOSED" | "APPROVED" | "REJECTED">("PROPOSED");

  // Digital Twin Proposal State
  const [activeProposal, setActiveProposal] = useState<SetupProposalResponse | null>(null);
  const [isGeneratingProposal, setIsGeneratingProposal] = useState<boolean>(false);
  const [proposalLoading, setProposalLoading] = useState<boolean>(true);
  // Wave 12 item 3: a missing active twin is a normal empty state, not an error and
  // never a silent auto-create.
  const [twinMissing, setTwinMissing] = useState<boolean>(false);
  const [creatingTwin, setCreatingTwin] = useState<boolean>(false);

  // Fetch real question details
  useEffect(() => {
    let isMounted = true;
    async function loadQuestion() {
      if (!qId) {
        setQuestion(null);
        setQuestionError(null);
        setQuestionLoading(false);
        return;
      }
      setQuestionLoading(true);
      setQuestionError(null);
      try {
        const q = await QuestionsApi.getQuestion(qId);
        if (isMounted) {
          setQuestion(q);
          setActiveInvestigationId(q.question_id);
          setActiveQuestionId(q.question_id);
        }
      } catch (err: any) {
        if (isMounted) {
          console.warn("Could not load question:", err);
          setQuestionError(err?.message || `Question '${qId}' not found or outside tenant isolation boundary.`);
        }
      } finally {
        if (isMounted) setQuestionLoading(false);
      }
    }
    loadQuestion();
    return () => {
      isMounted = false;
    };
  }, [qId, setActiveInvestigationId, setActiveQuestionId]);

  useEffect(() => {
    if (qId) return;
    let isMounted = true;
    setListLoading(true);
    QuestionsApi.listQuestions({ limit: 20 })
      .then((res) => {
        if (isMounted) setQuestionList(res.questions ?? []);
      })
      .catch(() => {
        if (isMounted) setQuestionList([]);
      })
      .finally(() => {
        if (isMounted) setListLoading(false);
      });
    return () => {
      isMounted = false;
    };
  }, [qId]);

  const loadActiveProposal = async () => {
    try {
      setProposalLoading(true);
      const res = await DigitalTwinApi.listProposals("active");
      if (res && res.proposals && res.proposals.length > 0) {
        const latest = res.proposals[0];
        setActiveProposal(latest);
        setProposalStatus(latest.status as any);
        setActiveProposalId(latest.id);
      } else {
        setActiveProposal(null);
      }
    } catch (err: any) {
      const status = err?.status ?? err?.statusCode ?? err?.response?.status;
      const text = String(err?.message || err?.detail || "").toUpperCase();
      if (status === 404 || text.includes("TWIN_NOT_FOUND") || text.includes("NOT FOUND")) {
        setTwinMissing(true);
      }
      console.warn("Could not load twin proposals:", err);
      setActiveProposal(null);
    } finally {
      setProposalLoading(false);
    }
  };

  useEffect(() => {
    loadActiveProposal();
  }, []);

  // Wave 12 item 3: the empty state creates the twin explicitly, on a click.
  const createTwinFromEmptyState = async () => {
    if (creatingTwin) return;
    setCreatingTwin(true);
    try {
      await DigitalTwinApi.createTwin("Active Vehicle Twin");
      setTwinMissing(false);
      await loadActiveProposal();
    } catch (err: any) {
      setSimError(err?.message || "Could not create a twin");
    } finally {
      setCreatingTwin(false);
    }
  };

  const handleGenerateProposal = async () => {
    if (isGeneratingProposal) return;
    setSimError(null);
    setIsGeneratingProposal(true);
    try {
      // Wave 12 item 2: never invent an engineering question. Without one, there is
      // nothing to investigate, so we ask for the question instead of fabricating it.
      if (!question) {
        setSimError("Enter an investigation question first - no proposal can be raised without one.");
        return;
      }
      const headline = `Setup Proposal for ${question.title}`;
      const created = await DigitalTwinApi.createProposal("active", headline);
      setActiveProposal(created);
      setProposalStatus(created.status as any);
      setActiveProposalId(created.id);

      // Link proposal to question
      if (question) {
        const existingDecisions = question.linked_decisions || [];
        if (!existingDecisions.includes(created.id)) {
          await QuestionsApi.updateQuestion(question.question_id, {
            status: "HYPOTHESIS_FORMED",
            linked_decisions: [...existingDecisions, created.id],
          }).catch(console.warn);
        }
      }
    } catch (err: any) {
      // Generation can take 40 s or more; a proxy may time out while the server still finishes and saves the
      // proposal. Tell the user to check before clicking again, so a retry does not create a duplicate.
      setSimError(`${formatApiError(err, "Proposal generation failed")} The server may still be finishing: reload and check for an existing proposal before trying again.`);
    } finally {
      setIsGeneratingProposal(false);
    }
  };

  // No simulation on mount, and none when the workspace vehicle changes underneath the page.
  // This effect used to POST /api/v1/simulate as soon as the page opened: the run is metered, so
  // reading a question spent a run before the user had asked for anything, and changing the
  // workspace vehicle spent another. The panel shows its inputs from the request defaults the
  // page already holds and stays at "Not run" until the user clicks Run experiment; the derived
  // numbers (damping ratio, heave frequency, peak travel, body RMS accel) appear only once a run
  // has actually happened, so nothing on the page presents a client-side default as a result.

  const handleRunExperiment = async () => {
    setSimError(null);
    try {
      const res = await runQuarterCarResolved({
        m_s: vehicle.mass_kg ? vehicle.mass_kg / 4 : undefined,
        k_s: rearSpring,
        c: rearLsc,
        k_t: 280000,
        duration: 3.0,
        dt: 0.005,
      });
      setSimResult(res);
      return res;
    } catch (e: any) {
      setSimError(formatApiError(e, "Verification run failed"));
      throw e;
    }
  };

  // Domain detection for dynamic causal reasoning
  const qTitle = question?.title?.toLowerCase() || "";
  const qIdLower = (qId ?? "").toLowerCase();
  const isTire = qIdLower.includes("tire") || qTitle.includes("tire") || qTitle.includes("grip");
  const isAero = qIdLower.includes("aero") || qTitle.includes("aero") || qTitle.includes("downforce") || qTitle.includes("balance");

  // Derived from the live quarter-car result; null until a run completes.
  const peakTravelMm: number | null =
    simResult && Array.isArray(simResult.susp_travel) && simResult.susp_travel.length > 0
      ? Math.max(...simResult.susp_travel.map((v: number) => Math.abs(v))) * 1000
      : null;

  // Layer state: Compact / Full data and the pinned panels and numbers.
  const layers = useStudioLayers("investigate");
  const STAGES = ["WHAT", "WHY", "EVIDENCE", "TEST"] as const;
  const PANEL_FOR_STAGE: Record<(typeof STAGES)[number], string> = {
    WHAT: "investigate.panel.what",
    WHY: "investigate.panel.why",
    EVIDENCE: "investigate.panel.evidence",
    TEST: "investigate.panel.test",
  };
  const visibility = panelVisibility(layers.mode, INVESTIGATE_PANELS, layers.pinned, PANEL_FOR_STAGE[activeStage]);
  const showPanel = (panelId: string) => {
    const stage = STAGES.find((s) => PANEL_FOR_STAGE[s] === panelId);
    if (!stage) return;
    setActiveStage(stage);
    if (layers.mode === "full" && typeof document !== "undefined") {
      document.getElementById(`panel-${panelId}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const evidenceCount = question?.linked_evidence?.length ?? 0;
  const cockpitValue = (id: string): CockpitNumber | null => {
    switch (id) {
      case "investigate.number.zeta":
        return simResult?.zeta_s != null ? { id, label: "Sprung damping ratio", value: simResult.zeta_s.toFixed(3), unit: "ζ" } : null;
      case "investigate.number.heave_freq":
        return simResult?.f_n_s != null ? { id, label: "Heave natural freq", value: simResult.f_n_s.toFixed(2), unit: "Hz" } : null;
      case "investigate.number.peak_travel":
        return peakTravelMm != null ? { id, label: "Peak suspension travel", value: peakTravelMm.toFixed(1), unit: "mm" } : null;
      case "investigate.number.evidence_channels":
        return question ? { id, label: "Linked evidence channels", value: String(evidenceCount), tone: "plain" } : null;
      case "investigate.number.rms_accel":
        return simResult?.rms_body_accel != null ? { id, label: "Body RMS accel", value: simResult.rms_body_accel.toFixed(3), unit: "m/s²" } : null;
      default:
        return null;
    }
  };
  const cockpitNumbers = cockpitNumberIds(INVESTIGATE_NUMBERS, layers.pinned)
    .map(cockpitValue)
    .filter((n): n is CockpitNumber => Boolean(n));

  const resetCandidate = () => {
    setRearLsc(2800);
    setRearSpring(38000);
    setFrontRh(28);
  };
  const runExperiment = () => {
    handleRunExperiment().catch(() => undefined);
  };

  if (questionLoading) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center gap-2 bg-black p-8 font-mono text-sm text-gray-400">
        <RefreshCw size={16} className="animate-spin text-signal" />
        <span>Retrieving engineering question ({qId})...</span>
      </div>
    );
  }

  if (!qId) {
    return (
      <div className="mx-auto max-w-3xl space-y-4 bg-black p-6">
        <Link href="/" className="inline-flex items-center gap-2 text-xs text-gray-400 hover:text-signal">
          <ArrowLeft size={14} /> Back to Command Center
        </Link>
        <Callout title="No question selected" testId="investigate-no-question">
          <p className="text-sm leading-relaxed text-gray-200">
            Nothing is loaded yet. An investigation starts from one of your engineering questions: pick one below, or raise a new one from the Command Center.
          </p>
        </Callout>
        {listLoading ? (
          <p className="flex items-center gap-2 font-mono text-xs text-gray-400">
            <RefreshCw size={14} className="animate-spin text-signal" /> Loading your questions...
          </p>
        ) : questionList.length > 0 ? (
          <div className="space-y-1.5" data-testid="investigate-question-picker">
            {questionList.map((q) => (
              <Link
                key={q.question_id}
                href={`/investigate?id=${encodeURIComponent(q.question_id)}`}
                className="flex flex-wrap items-baseline justify-between gap-2 rounded border border-hairline bg-panel px-3 py-2 hover:border-signal/50"
              >
                <span className="min-w-0 break-words text-sm text-gray-100">{q.title}</span>
                <span className="font-mono text-xs text-gray-500">
                  {q.question_id} · {String(q.severity ?? "").toLowerCase() || "no severity"}
                </span>
              </Link>
            ))}
          </div>
        ) : (
          <p className="text-xs text-gray-400">
            No questions exist for this organization yet, so there is nothing to investigate. Raise one from the Command Center and it will appear here.
          </p>
        )}
        <Link href="/" className={BTN}>
          Command Center
        </Link>
      </div>
    );
  }

  if (questionError || !question) {
    return (
      <div className="mx-auto max-w-2xl space-y-4 bg-black p-6">
        <Link href="/" className="inline-flex items-center gap-2 text-xs text-gray-400 hover:text-signal">
          <ArrowLeft size={14} /> Back to Command Center
        </Link>
        <Callout tone="bad" title="Engineering question not found" role="alert" testId="investigate-not-found">
          <p className="flex items-start gap-2">
            <AlertCircle size={14} className="mt-0.5 shrink-0" />
            <span>{questionError || `No engineering question with ID '${qId}' exists for your active organization.`}</span>
          </p>
        </Callout>
        <Link href="/" className={BTN}>
          Return to Command Center
        </Link>
      </div>
    );
  }

  const confidence = (question as { confidence?: number }).confidence;
  const envelopeMm = 50.0;
  const mechanismTitle = isTire
    ? "Tire saturation and slip envelope"
    : isAero
      ? "Aerodynamic centre of pressure"
      : "Damper velocity and platform damping";
  const mechanism: Array<{ step: string; body: string }> = isTire
    ? [
        { step: "Lateral weight transfer and slip angle", body: "Lateral load transfer [dFz = m * ay * (hcg / t)] shifts normal load outward. The front axle slip angle approaches the peak slip angle and the tire saturates non-linearly (Pacejka MF5.2)." },
        { step: "Cornering stiffness loss", body: "Past the peak slip angle the normalised cornering stiffness drops. Lateral force capacity saturates and the car stops following steering input, which reads as understeer." },
        { step: "Load distribution through ARB stiffness", body: "Reducing front anti-roll bar stiffness shifts roll resistance rearward, unloads the front outer tire and recovers slip angle margin." },
      ]
    : isAero
      ? [
          { step: "Dynamic ride height and pitch", body: "Coupled heave and pitch excitation makes ride height vary. Splitter and diffuser clearance oscillate during combined braking and yaw." },
          { step: "Diffuser expansion separation", body: "When rear ride height rises, the diffuser expansion can exceed the adverse pressure gradient limit and the flow separates, cutting downforce." },
          { step: "Centre of pressure migration", body: "The aerodynamic centre of pressure shifts, which destabilises the entry platform in medium and high speed turns." },
        ]
      : [
          { step: "Dynamic weight transfer and damper velocity", body: "Under trail braking, longitudinal transfer [dFz = m * ax * (hcg / L)] unloads the rear axle and the rear damper moves through its low-speed rebound range." },
          { step: "Low-speed rebound damping force", body: "If the damping ratio [zeta = c / (2 * sqrt(ks * ms))] is low, the rear body lifts instead of holding a flat platform." },
          { step: "Diffuser platform disturbance", body: "Under-floor ground effect is sensitive to ride height. Rear extension moves the diffuser away from its optimum and costs rear downforce on corner entry." },
        ];
  const travelSeries =
    simResult && Array.isArray(simResult.time) && Array.isArray(simResult.susp_travel) && simResult.time.length > 1
      ? { t: simResult.time as number[], y: (simResult.susp_travel as number[]).map((v) => v * 1000) }
      : null;

  const frame = (stage: (typeof STAGES)[number], title: string, body: React.ReactNode) => {
    const panelId = PANEL_FOR_STAGE[stage];
    return (
      <section
        key={stage}
        id={`panel-${panelId}`}
        data-testid={`investigate-panel-${stage.toLowerCase()}`}
        data-panel-state={visibility.shown.includes(panelId) ? "shown" : "hidden"}
        className={panelClassName(visibility, panelId)}
      >
        <PanelFrame title={title} pinned={layers.pinned.includes(panelId)}>
          {body}
        </PanelFrame>
      </section>
    );
  };

  const evidenceRows = question.linked_evidence ?? [];

  return (
    <StudioShell
      pageId="investigate"
      title="Telemetry Investigation"
      subtitle={`${question.question_id} · ${question.title}`}
      methodLabel="Quarter-car ODE"
      status={{ label: question.status.replace(/_/g, " "), tone: "idle" }}
      numbers={cockpitNumbers}
      primaryAction={{ label: "Run experiment", onClick: runExperiment }}
      secondaryActions={
        <>
          <Link href="/" className={BTN}>
            <ArrowLeft size={12} /> Command Center
          </Link>
          <NextStepLink />
        </>
      }
      onReset={resetCandidate}
      mode={layers.mode}
      onModeChange={layers.setMode}
      pinned={layers.pinned}
      onPin={layers.pin}
      inventory={INVESTIGATE_INVENTORY}
      leftCards={
        <>
          <VerdictRail
            status={simResult ? "COMPLETED" : "NOT_RUN"}
            statusLabel={simResult ? "Run complete" : "Not run"}
            solverVersion={simResult?.solver ?? null}
            runId={simulation.activeRunId}
            heroes={[
              { label: "Question status", value: question.status.replace(/_/g, " ") },
              { label: "Severity", value: question.severity },
              ...(typeof confidence === "number" && confidence > 0
                ? [{ label: "Backend correlation confidence", value: `${Math.round(confidence * 100)}%` }]
                : []),
            ]}
          />
          <StudioCard title="Test conditions" testId="investigate-test-conditions">
            <KV
              rows={[
                { label: "Vehicle", value: `${vehicle.name} (${vehicle.version})` },
                { label: "Setup", value: `${setup.name} (${setup.version})` },
                { label: "Track", value: track.name },
                { label: "Session", value: sessionName },
                { label: "Model", value: modelVersion },
              ]}
            />
          </StudioCard>
          {twinMissing ? (
            <StudioCard title="Digital twin">
              <div data-testid="twin-empty-state">
                <p className="mb-2 text-xs text-gray-300">
                  This workspace has no active twin, so there is nothing to investigate against. Create one to start.
                </p>
                <button type="button" onClick={createTwinFromEmptyState} disabled={creatingTwin} data-testid="create-twin-cta" className={BTN_PRIMARY}>
                  {creatingTwin ? "Creating twin..." : "Create Twin"}
                </button>
              </div>
            </StudioCard>
          ) : null}
        </>
      }
      numbersColumn={{
        rows: [
          { label: "Rear low-speed damping", value: rearLsc.toLocaleString("en-US"), unit: "Ns/m" },
          { label: "Rear spring stiffness", value: rearSpring.toLocaleString("en-US"), unit: "N/m" },
          { label: "Front static ride height", value: String(frontRh), unit: "mm" },
          { label: "Sprung mass", value: vehicle.mass_kg ? String(vehicle.mass_kg / 4) : "Not available", unit: "kg" },
          { label: "Tire rate", value: (280000).toLocaleString("en-US"), unit: "N/m" },
          { label: "Run length", value: "3.0", unit: "s" },
          ...(simResult?.rms_body_accel != null ? [{ label: "Body RMS accel", value: simResult.rms_body_accel.toFixed(3), unit: "m/s²" }] : []),
        ],
        allInputsLabel: "All inputs",
        allInputs: (
          <div className="space-y-2" data-testid="investigate-inputs">
            <ParamSlider testId="param-rear-lsc" label="Rear low-speed damping (c_rear)" unit="Ns/m" value={rearLsc} baseline={2800} min={2200} max={3400} step={10} onChange={setRearLsc} />
            <ParamSlider testId="param-rear-spring" label="Rear main spring (k_spring_rear)" unit="N/m" value={rearSpring} baseline={38000} min={30000} max={45000} step={100} onChange={setRearSpring} />
            <ParamSlider testId="param-front-rh" label="Front static ride height" unit="mm" value={frontRh} baseline={28} min={20} max={35} step={0.5} onChange={setFrontRh} />
            <p className="text-xs text-gray-500">Front ride height is recorded with the candidate but is not an input to the quarter-car run.</p>
            <div className="flex gap-2">
              <button type="button" onClick={runExperiment} className={BTN_PRIMARY}>
                Run experiment
              </button>
              <button type="button" onClick={resetCandidate} className={BTN}>
                Reset to baseline
              </button>
            </div>
          </div>
        ),
      }}
      footer={{
        build: simResult?.model_version ?? modelVersion,
        inputHash: null,
        runAt: null,
        acceptance: null,
      }}
    >
      <div className="flex flex-col gap-3 p-0">
        {simError ? (
          <Callout tone="bad" role="alert" testId="investigate-error">
            <div className="flex items-start justify-between gap-3">
              <span>{simError}</span>
              <button type="button" onClick={() => setSimError(null)} className="shrink-0 font-mono text-gray-300 hover:text-signal">
                Dismiss
              </button>
            </div>
          </Callout>
        ) : null}

        <div className="rounded border border-hairline bg-panel">
          <div className="space-y-3 p-2">
            {frame(
              "WHAT",
              "What is happening?",
              <div className="space-y-3">
                <p className="text-xs leading-relaxed text-gray-300">{question.question_text}</p>
                <div className="grid gap-3 md:grid-cols-2">
                  <Group title="Operating conditions">
                    <KV
                      rows={[
                        { label: "Target vehicle", value: question.vehicle_id },
                        { label: "Base setup", value: question.setup_id },
                        { label: "Severity", value: question.severity },
                        { label: "Source", value: question.source.replace(/_/g, " ") },
                      ]}
                    />
                  </Group>
                  <Group title="Subsystem and record">
                    <KV
                      rows={[
                        { label: "Subsystem", value: question.context?.subsystem || question.vehicle_id },
                        { label: "Status", value: question.status.replace(/_/g, " ") },
                        ...((question.author_name || (question as any).created_by) ? [{ label: "Author", value: question.author_name || (question as any).created_by }] : []),
                        { label: "Question ID", value: question.question_id },
                      ]}
                    />
                  </Group>
                </div>
                {evidenceRows.length > 0 ? (
                  <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3" data-testid="investigate-evidence-cards">
                    {evidenceRows.map((ev: any, idx: number) => (
                      <div key={idx} className="rounded border border-hairline bg-panel p-2.5">
                        <div className="text-xs uppercase tracking-wide text-gray-500">{ev.label || `Observed channel ${idx + 1}`}</div>
                        {ev.value ? <div className="mt-1 font-mono text-sm text-white">{ev.value}</div> : null}
                        {ev.residual ? <div className="mt-0.5 text-xs text-gray-400">{ev.residual}</div> : null}
                        {ev.state ? (
                          <div className="mt-1.5">
                            <Tag>{ev.state}</Tag>
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>
                ) : (
                  <Callout>No direct telemetry evidence channels are linked to this question yet.</Callout>
                )}
                <div className="flex justify-end">
                  <button type="button" onClick={() => setActiveStage("WHY")} className={BTN_PRIMARY}>
                    Analyze root cause <ArrowRight size={12} />
                  </button>
                </div>
              </div>,
            )}

            {frame(
              "WHY",
              "Why? Physical mechanism",
              <div className="space-y-3">
                <Callout title={mechanismTitle}>
                  Reference mechanism for this subsystem. It is reasoning, not a result computed from this run.
                </Callout>
                <ol className="space-y-2">
                  {mechanism.map((m, i) => (
                    <li key={m.step} className="flex gap-2.5 rounded border border-hairline bg-panel p-3">
                      <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-signal/60 font-mono text-xs text-signal">{i + 1}</span>
                      <div>
                        <div className="text-xs font-semibold uppercase tracking-wide text-gray-200">{m.step}</div>
                        <p className="mt-1 text-xs leading-relaxed text-gray-400">{m.body}</p>
                      </div>
                    </li>
                  ))}
                </ol>
                <div className="flex justify-end">
                  <button type="button" onClick={() => setActiveStage("EVIDENCE")} className={BTN_PRIMARY}>
                    Inspect evidence <ArrowRight size={12} />
                  </button>
                </div>
              </div>,
            )}

            {frame(
              "EVIDENCE",
              "What evidence supports this?",
              <div className="space-y-3">
                <Group title="Simulated suspension travel" aside={<Tag>{simResult?.solver ?? "no run yet"}</Tag>}>
                  {travelSeries ? (
                    <TravelPlot t={travelSeries.t} y={travelSeries.y} />
                  ) : (
                    <p className="text-xs text-gray-400">Run the experiment to plot the suspension travel trace.</p>
                  )}
                  <p className="mt-2 text-xs text-gray-500">
                    This is the forward simulation only. No measured telemetry trace is linked to this question, so no overlay or residual is drawn.
                  </p>
                </Group>
                <Group title="Channel correlation and error bounds">
                  {evidenceRows.length > 0 ? (
                    <DataTable
                      testId="investigate-correlation-table"
                      rows={evidenceRows as any[]}
                      rowKey={(r: any) => String(r.label ?? Math.random())}
                      columns={[
                        { key: "ch", header: "Channel", render: (r: any) => r.label ?? "Channel" },
                        { key: "m", header: "Measured", render: (r: any) => r.value ?? "not recorded" },
                        { key: "s", header: "Simulated", render: (r: any) => r.simulated ?? "not recorded" },
                        { key: "r", header: "Residual", render: (r: any) => r.residual ?? "not recorded" },
                        { key: "st", header: "State", render: (r: any) => r.state ?? "UNAVAILABLE" },
                      ]}
                    />
                  ) : (
                    <p className="text-xs text-gray-400">No linked evidence available. Attach telemetry or simulation evidence to this investigation.</p>
                  )}
                </Group>
                <div className="flex justify-end">
                  <button type="button" onClick={() => setActiveStage("TEST")} className={BTN_PRIMARY}>
                    Formulate candidate setup <ArrowRight size={12} />
                  </button>
                </div>
              </div>,
            )}

            {frame(
              "TEST",
              "What should I test?",
              <div className="space-y-3">
                <Group title="Predicted consequences" aside={<Tag tone={simResult ? "lime" : "plain"}>{simResult ? "run complete" : "awaiting experiment"}</Tag>}>
                  {simResult ? (
                    <KV
                      rows={[
                        ...(simResult.zeta_s != null ? [{ label: "Sprung damping ratio ζ", value: simResult.zeta_s.toFixed(3) }] : []),
                        ...(simResult.f_n_s != null ? [{ label: "Heave natural frequency", value: `${simResult.f_n_s.toFixed(2)} Hz` }] : []),
                        ...(peakTravelMm != null ? [{ label: "Peak suspension travel", value: `${peakTravelMm.toFixed(1)} mm` }] : []),
                      ]}
                    />
                  ) : (
                    <p className="text-xs text-gray-400">Press Run experiment to solve the candidate setup. Candidate inputs are under All inputs.</p>
                  )}
                  <p className="mt-2 text-xs text-gray-500">Lap time delta and rear yaw damping are not quarter-car outputs, so they are not shown.</p>
                </Group>

                {peakTravelMm != null ? (
                  peakTravelMm >= envelopeMm ? (
                    <Callout tone="bad" title="Travel exceeds the envelope" testId="investigate-envelope">
                      Peak travel {peakTravelMm.toFixed(1)} mm is over the {envelopeMm.toFixed(1)} mm linear damper envelope. Increase bump-stop engagement or spring rate.
                    </Callout>
                  ) : peakTravelMm >= 0.9 * envelopeMm ? (
                    <Callout title="Travel within 90% of the envelope" testId="investigate-envelope">
                      Peak travel {peakTravelMm.toFixed(1)} mm against the {envelopeMm.toFixed(1)} mm linear damper envelope.
                    </Callout>
                  ) : (
                    <Callout title="Pass" testId="investigate-envelope">
                      Peak travel {peakTravelMm.toFixed(1)} mm is inside the {envelopeMm.toFixed(1)} mm envelope.
                    </Callout>
                  )
                ) : null}

                {proposalLoading ? (
                  <p className="text-xs text-gray-400">Loading digital twin proposals...</p>
                ) : !activeProposal ? (
                  <div data-testid="no-active-proposal" className="space-y-2 rounded border border-dashed border-signal/40 bg-panel p-3">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-semibold uppercase tracking-wide text-gray-200">No active proposal</span>
                      <Tag>unbound twin</Tag>
                    </div>
                    <p className="text-xs text-gray-400">
                      No setup proposal exists for this digital twin. Generate a candidate proposal from the current simulation to enable sign-off.
                    </p>
                    <button data-testid="btn-generate-proposal" disabled={isGeneratingProposal} onClick={handleGenerateProposal} className={`${BTN_PRIMARY} w-full`}>
                      <Sparkles size={13} />
                      {isGeneratingProposal ? "Simulating feasible candidates..." : "Generate setup proposal from current simulation"}
                    </button>
                  </div>
                ) : (
                  <ApprovalState
                    key={activeProposal.id}
                    proposalId={activeProposal.id}
                    status={proposalStatus}
                    approvedByRole={activeProposal.approved_by_role || "Role not recorded"}
                    approvedAt={activeProposal.approved_at}
                    approvalSignature={activeProposal.approval_signature}
                    proposalHash={activeProposal.proposal_hash}
                    onStatusChange={(st) => {
                      setProposalStatus(st);
                      loadActiveProposal();
                    }}
                  />
                )}
              </div>,
            )}
          </div>
          <PanelChips
            panels={INVESTIGATE_PANELS}
            activeId={PANEL_FOR_STAGE[activeStage]}
            pinned={layers.pinned}
            onShow={showPanel}
            onPin={layers.pin}
            variant="in-card"
          />
        </div>
      </div>
    </StudioShell>
  );
}

/** Suspension travel against time from the run itself. Axis labels carry the real min and max. */
function TravelPlot({ t, y }: { t: number[]; y: number[] }) {
  const W = 600;
  const H = 220;
  const pad = { l: 44, r: 10, t: 10, b: 24 };
  const tMin = t[0];
  const tMax = t[t.length - 1];
  const yMin = Math.min(...y);
  const yMax = Math.max(...y);
  const ySpan = yMax - yMin || 1;
  const x = (v: number) => pad.l + ((v - tMin) / (tMax - tMin || 1)) * (W - pad.l - pad.r);
  const yy = (v: number) => H - pad.b - ((v - yMin) / ySpan) * (H - pad.t - pad.b);
  const step = Math.max(1, Math.floor(t.length / 400));
  const pts = t.filter((_, i) => i % step === 0).map((tv, i) => `${x(tv).toFixed(1)},${yy(y[i * step]).toFixed(1)}`).join(" ");
  return (
    <svg data-testid="investigate-travel-plot" viewBox={`0 0 ${W} ${H}`} className="h-auto w-full" role="img" aria-label="Simulated suspension travel against time">
      <rect x={pad.l} y={pad.t} width={W - pad.l - pad.r} height={H - pad.t - pad.b} fill="none" stroke="rgba(255,255,255,0.10)" />
      <polyline points={pts} fill="none" stroke="#C8F04B" strokeWidth="2" />
      <text x={pad.l - 4} y={pad.t + 8} textAnchor="end" fontSize="10" fill="#9CA3AF">{yMax.toFixed(1)}</text>
      <text x={pad.l - 4} y={H - pad.b} textAnchor="end" fontSize="10" fill="#9CA3AF">{yMin.toFixed(1)}</text>
      <text x={pad.l} y={H - 6} fontSize="10" fill="#9CA3AF">{tMin.toFixed(1)} s</text>
      <text x={W - pad.r} y={H - 6} textAnchor="end" fontSize="10" fill="#9CA3AF">{tMax.toFixed(1)} s</text>
      <text x={pad.l + 6} y={H - pad.b - 6} fontSize="10" fill="#9CA3AF">travel, mm</text>
    </svg>
  );
}

export default function InvestigatePage() {
  return (
    <Suspense fallback={<div className="min-h-screen bg-black p-8 font-mono text-gray-400">Loading engineering investigation...</div>}>
      <InvestigateContent />
    </Suspense>
  );
}
