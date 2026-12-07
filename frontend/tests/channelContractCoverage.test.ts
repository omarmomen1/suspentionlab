import { describe, expect, it } from "vitest";
import { parseHeaderName } from "../lib/telemetryCsv";

/**
 * Every header form the correlation page handled before the contract existed must
 * still map to the same channel the page posts today. This is the guard for the
 * switch: if the contract loses an alias, one of these lines goes red.
 */
const OLD_HEADER_FORMS: Array<[string, string]> = [
  ["Time", "time"], ["t", "time"], ["timestamp", "time"], ["time_s", "time"],
  ["sec", "time"], ["seconds", "time"], ["elapsed_time", "time"], ["Time (s)", "time"],
  ["Distance", "distance"], ["dist", "distance"], ["distance_m", "distance"], ["lap_dist", "distance"],
  ["Speed", "speed"], ["speed", "speed"], ["gps_speed", "speed"], ["v", "speed"],
  ["vehicle_speed", "speed"], ["speed_kmh", "speed"], ["v_kph", "speed"],
  ["ground_speed", "speed"], ["car_speed", "speed"], ["Speed (km/h)", "speed"], ["Speed (mph)", "speed"],
  ["G_Lat", "lat_g"], ["latacc", "lat_g"], ["lat_acc", "lat_g"], ["lataccel", "lat_g"],
  ["lat_accel", "lat_g"], ["ay", "lat_g"], ["lateral_acc", "lat_g"], ["lat_g", "lat_g"], ["g_force_lat", "lat_g"],
  ["G_Lon", "long_g"], ["inlineacc", "long_g"], ["lonacc", "long_g"], ["lon_g", "long_g"], ["lonaccel", "long_g"],
  ["longaccel", "long_g"], ["ax", "long_g"], ["long_acc", "long_g"], ["long_g", "long_g"], ["g_force_long", "long_g"],
  ["G_Vert", "vert_g"], ["vertacc", "vert_g"], ["az", "vert_g"], ["vert_g", "vert_g"], ["vertaccel", "vert_g"],
  ["vert_acc", "vert_g"], ["heave_accel", "vert_g"], ["g_force_vert", "vert_g"],
  ["SuspTravel_FL", "damper_fl"], ["susp_fl", "damper_fl"], ["damper_fl", "damper_fl"], ["damper_disp_fl", "damper_fl"],
  ["SuspTravel_FR", "damper_fr"], ["susp_fr", "damper_fr"], ["damper_fr", "damper_fr"], ["damper_disp_fr", "damper_fr"],
  ["SuspTravel_RL", "damper_rl"], ["susp_rl", "damper_rl"], ["damper_rl", "damper_rl"], ["damper_disp_rl", "damper_rl"],
  ["SuspTravel_RR", "damper_rr"], ["susp_rr", "damper_rr"], ["damper_rr", "damper_rr"], ["damper_disp_rr", "damper_rr"],
  ["RideHeight_FL", "rh_fl"], ["rh_fl", "rh_fl"],
  ["SteerAngle", "steer_deg"], ["steer_deg", "steer_deg"], ["steering", "steer_deg"],
  ["steer", "steer_deg"], ["steering_angle", "steer_deg"],
  ["BrakePress_F", "brake_bar"], ["brake_front", "brake_bar"], ["brake_press", "brake_bar"], ["brake", "brake_bar"],
  ["ThrottlePos", "throttle_pct"], ["throttle_pos", "throttle_pct"], ["tps", "throttle_pct"], ["throttle", "throttle_pct"],
  ["EngineRPM", "rpm"], ["rpm", "rpm"], ["engine_rpm", "rpm"],
];

describe("the contract keeps every header form the page handled", () => {
  it.each(OLD_HEADER_FORMS)("%s still maps to %s", (header, expected) => {
    expect(parseHeaderName(header).key).toBe(expected);
  });

  it("does not let a single-letter token match as a substring", () => {
    expect(parseHeaderName("ThrottlePos").key).toBe("throttle_pct");
    expect(parseHeaderName("Vehicle Speed").key).toBe("speed");
  });
});
