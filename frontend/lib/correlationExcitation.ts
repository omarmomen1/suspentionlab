/**
 * What drives each correlation model. Read from
 * backend/services/telemetry_correlation_service.py, compare_measured_vs_model.
 *
 * Except for the lap sim, the model is not driven by the user's road or driver
 * inputs. It is driven by a fixed synthetic input, and the measured channels are
 * compared against what that input produces.
 */
export type ExcitationKind = "synthetic" | "from_upload";

export interface Excitation {
  kind: ExcitationKind;
  text: string;
}

const SINE_NOTE = "Looped after 2.5 s on longer sessions.";

export function correlationExcitation(model: string): Excitation {
  switch (model) {
    case "quarter_car":
      return { kind: "synthetic", text: `A fixed synthetic sine road: 12.5 mm amplitude at 1.82 Hz, not your road. ${SINE_NOTE}` };
    case "digital_twin":
      return { kind: "synthetic", text: `A fixed synthetic sine road: 12.5 mm amplitude at 1.82 Hz, not your road. ${SINE_NOTE}` };
    case "half_car":
      return { kind: "synthetic", text: `A fixed synthetic sine road: 12.5 mm amplitude at 1.8 Hz, not your road. ${SINE_NOTE}` };
    case "full_car":
      return {
        kind: "synthetic",
        text: "Fixed synthetic sine roads, not your road: heave 12.5 mm at 1.8 Hz, pitch 18 mm at 0.4 Hz, roll 25 mm at 0.25 Hz.",
      };
    case "handling":
      return {
        kind: "synthetic",
        text: "A fixed synthetic manoeuvre, not your driver inputs: 30 m/s start, steering 0.045 sin(0.35 t) rad, throttle 0.25, at most 6 s.",
      };
    case "lap_sim":
      return { kind: "from_upload", text: "Driven by the speed and lateral g in your upload." };
    default:
      return { kind: "synthetic", text: "Not stated for this model." };
  }
}
