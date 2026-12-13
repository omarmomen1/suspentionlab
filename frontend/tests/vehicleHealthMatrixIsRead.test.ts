import { describe, it, expect, vi, beforeEach } from "vitest";
import { VehicleHealthApi } from "../lib/api_client";
import * as apiModule from "../lib/api";

/**
 * The Vehicle Health Matrix is the panel that looks most like a live instrument, and it used to
 * invent five of its six tiles: a residual nobody computed, residuals_clean from the existence of a
 * run id, HEALTHY when the run-decision call failed, a typed 100 Hz and 14 channels, a twin id of
 * "active", 58% travel utilisation, slip_envelope_safe true, and WITHIN_LIMITS whenever a decision
 * existed at all.
 *
 * The rule these tests hold it to is the user's: a surface may render a number or a state only from
 * a payload field, and a null renders "not reported". So each test drives the summary with a payload
 * and reads what came back, and each test drives it with a failed call and checks that nothing was
 * filled in.
 */

const URLS = {
  validity: "/api/v1/models/validity",
  vnv: "/api/v1/vnv/run",
  telemetry: "/api/v1/telemetry/stats",
  decision: "/api/v1/runs/",
  twin: "/api/v1/twins/",
};

function route(handlers: Record<string, () => unknown>) {
  return vi.spyOn(apiModule, "apiJson").mockImplementation((async (url: string) => {
    for (const [key, handler] of Object.entries(handlers)) {
      if (url.startsWith(key)) return handler();
    }
    throw new Error(`unrouted ${url}`);
  }) as never);
}

/** What the backend actually sends for each call the summary makes. */
const FULL_PAYLOAD = {
  [URLS.validity]: () => ({
    model: "quarter_car",
    score: 72.5,
    band: "Medium",
    status_tier: "CONDITIONAL",
    summary: "3 validated, 1 warnings, 0 unsupported.",
    checks: [{ label: "Sprung mass", status: "pass", detail: "" }],
  }),
  [URLS.vnv]: () => ({ summary: { total: 12, passed: 11 } }),
  [URLS.telemetry]: () => ({
    hub: { active_sessions: 1, total_subscribers: 2, rejections: {} },
    gateway: {
      session_id: "sess-live",
      total_received: 480,
      total_valid: 470,
      dropped_packets: 10,
      current_rate_hz: 100,
      metadata: { parameter_version: "PRO-AeroV2" },
    },
  }),
  [URLS.decision]: () => ({
    run: "RUN-7ceb75",
    verdict: "WARNING",
    headline: "Setup usable — review flagged items",
    primary_reason: "Peak suspension travel is 62.0 mm",
  }),
  [URLS.twin]: () => ({
    id: "twin-42",
    calibration_count: 2,
    last_identification: { f_n_hz: 1.34, confidence: 0.88 },
  }),
};

describe("the Vehicle Health Matrix reads its six tiles from the payload", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("reports the values the payload sent", async () => {
    route(FULL_PAYLOAD);

    const summary = await VehicleHealthApi.assessAggregateHealth({
      modelParams: { m_s: 320, k_s: 38000, c: 2200 },
      telemetryCorrelation: 0.9,
      activeRunLabel: "RUN-7ceb75",
    });

    expect(summary.model_confidence.score).toBe(72.5);
    expect(summary.model_confidence.band).toBe("Medium");
    expect(summary.model_confidence.checks_pass).toBe(1);
    expect(summary.model_confidence.checks_total).toBe(1);
    expect(summary.model_confidence.model).toBe("quarter_car");

    expect(summary.telemetry_freshness.status).toBe("STREAMING");
    expect(summary.telemetry_freshness.rate_hz).toBe(100);
    expect(summary.telemetry_freshness.packets_received).toBe(480);

    expect(summary.simulation_health.status).toBe("DEGRADED");
    expect(summary.simulation_health.verdict).toBe("WARNING");
    expect(summary.simulation_health.headline).toBe("Setup usable — review flagged items");

    expect(summary.validation_health.cases_passed).toBe(11);
    expect(summary.validation_health.cases_total).toBe(12);

    expect(summary.digital_twin_health.status).toBe("VALIDATED");
    expect(summary.digital_twin_health.twin_id).toBe("twin-42");
    expect(summary.digital_twin_health.calibration_count).toBe(2);
    expect(summary.digital_twin_health.identified_freq_hz).toBe(1.34);
    expect(summary.digital_twin_health.confidence).toBe(0.88);
  });

  it("never fills a tile the payload did not send", async () => {
    route({
      [URLS.validity]: () => {
        throw new Error("API 500 Internal Server Error");
      },
      [URLS.vnv]: () => {
        throw new Error("API 500 Internal Server Error");
      },
      [URLS.telemetry]: () => {
        throw new Error("API 500 Internal Server Error");
      },
      [URLS.decision]: () => {
        throw new Error("API 500 Internal Server Error");
      },
      [URLS.twin]: () => {
        throw new Error("API 500 Internal Server Error");
      },
    });

    const summary = await VehicleHealthApi.assessAggregateHealth({
      modelParams: { m_s: 320 },
      activeRunLabel: "RUN-7ceb75",
    });

    // The six tiles, none of them invented.
    expect(summary.model_confidence.score).toBeNull();
    expect(summary.model_confidence.band).toBeNull();
    expect(summary.model_confidence.checks_pass).toBeNull();
    expect(summary.telemetry_freshness.rate_hz).toBeNull();
    expect(summary.telemetry_freshness.channels_count).toBeNull();
    expect(summary.simulation_health.convergence).toBeNull();
    expect(summary.simulation_health.residuals_clean).toBeNull();
    expect(summary.simulation_health.verdict).toBeNull();
    expect(summary.digital_twin_health.twin_id).toBeNull();
    expect(summary.digital_twin_health.identified_freq_hz).toBeNull();
    expect(summary.operating_envelope.status).toBeNull();
    expect(summary.operating_envelope.travel_utilization_pct).toBeNull();
    expect(summary.operating_envelope.slip_envelope_safe).toBeNull();
  });

  it("does not read a failed run-decision call as a healthy run", async () => {
    route({
      ...FULL_PAYLOAD,
      [URLS.decision]: () => {
        throw new Error("API 503 Service Unavailable");
      },
    });

    const summary = await VehicleHealthApi.assessAggregateHealth({
      modelParams: { m_s: 320 },
      activeRunLabel: "RUN-7ceb75",
    });

    expect(summary.simulation_health.status).not.toBe("HEALTHY");
    expect(summary.simulation_health.status).toBe("DATA_UNAVAILABLE");
    expect(summary.failure?.source).toBe("runs/decision");
  });

  it("does not claim an envelope check nothing ran", async () => {
    route(FULL_PAYLOAD);

    const summary = await VehicleHealthApi.assessAggregateHealth({
      modelParams: { m_s: 320 },
      activeRunLabel: "RUN-7ceb75",
    });

    // A decision existing is not an envelope result. 58% Used and WITHIN_LIMITS came from nowhere.
    expect(summary.operating_envelope.status).toBeNull();
    expect(summary.operating_envelope.travel_utilization_pct).toBeNull();
    expect(summary.operating_envelope.slip_envelope_safe).toBeNull();
  });

  it("says IDLE only when the gateway answered and has received nothing", async () => {
    route({
      ...FULL_PAYLOAD,
      [URLS.telemetry]: () => ({
        hub: { active_sessions: 0 },
        gateway: { session_id: "sess-live", total_received: 0, current_rate_hz: 0 },
      }),
    });

    const summary = await VehicleHealthApi.assessAggregateHealth({ modelParams: { m_s: 320 } });

    expect(summary.telemetry_freshness.status).toBe("IDLE");
    expect(summary.telemetry_freshness.rate_hz).toBe(0);
    expect(summary.telemetry_freshness.packets_received).toBe(0);
  });
});
