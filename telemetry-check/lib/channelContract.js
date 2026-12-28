/**
 * Generated. Do not edit by hand.
 * Source: frontend/lib/channelContract.json, itself generated from
 * src/suspensionlab/physics/telemetry_dataset.py by scripts/export_channel_contract.py.
 * Regenerate with: node scripts/sync-contract.mjs
 */
export const CONTRACT = {
  "version": 1,
  "generated_from": "src/suspensionlab/physics/telemetry_dataset.py::_UNIVERSAL_ONTOLOGY_MAP",
  "note": "Generated. Do not edit by hand. Run python3 scripts/export_channel_contract.py.",
  "channels": {
    "brake_bar": {
      "unit": "bar",
      "aliases": {
        "brake": 1,
        "brake_bar": 1,
        "brake_pres": 1,
        "brake_press": 1,
        "brake_psi": 0.0689476,
        "p_brake": 1,
        "p_brake_f": 1
      },
      "units": {
        "bar": 1,
        "psi": 0.0689476
      },
      "exact_aliases": [],
      "api_key": "brake_bar"
    },
    "damper_fl": {
      "unit": "mm",
      "aliases": {
        "damper_disp_fl": 1,
        "damper_fl": 1,
        "damper_pos_fl": 1,
        "r_damper_fl": 1,
        "s_damper_fl": 1,
        "susp_fl": 1,
        "susp_travel_fl": 1,
        "susptravel_fl": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "damper_fl"
    },
    "damper_fr": {
      "unit": "mm",
      "aliases": {
        "damper_disp_fr": 1,
        "damper_fr": 1,
        "damper_pos_fr": 1,
        "r_damper_fr": 1,
        "s_damper_fr": 1,
        "susp_fr": 1,
        "susp_travel_fr": 1,
        "susptravel_fr": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "damper_fr"
    },
    "damper_rl": {
      "unit": "mm",
      "aliases": {
        "damper_disp_rl": 1,
        "damper_pos_rl": 1,
        "damper_rl": 1,
        "r_damper_rl": 1,
        "s_damper_rl": 1,
        "susp_rl": 1,
        "susp_travel_rl": 1,
        "susptravel_rl": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "damper_rl"
    },
    "damper_rr": {
      "unit": "mm",
      "aliases": {
        "damper_disp_rr": 1,
        "damper_pos_rr": 1,
        "damper_rr": 1,
        "r_damper_rr": 1,
        "s_damper_rr": 1,
        "susp_rr": 1,
        "susp_travel_rr": 1,
        "susptravel_rr": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "damper_rr"
    },
    "distance": {
      "unit": "m",
      "aliases": {
        "dist": 1,
        "distance": 1,
        "lap_dist": 1,
        "odometer": 1
      },
      "units": {
        "m": 1
      },
      "exact_aliases": [],
      "api_key": "distance"
    },
    "gear": {
      "unit": "-",
      "aliases": {
        "gear": 1,
        "n_gear": 1
      },
      "units": {
        "-": 1
      },
      "exact_aliases": [],
      "api_key": "gear"
    },
    "gps_alt": {
      "unit": "m",
      "aliases": {
        "altitude": 1,
        "gps_alt": 1
      },
      "units": {
        "m": 1
      },
      "exact_aliases": [],
      "api_key": "gps_alt"
    },
    "gps_lat": {
      "unit": "deg",
      "aliases": {
        "gps_lat": 1,
        "latitude": 1
      },
      "units": {
        "deg": 1
      },
      "exact_aliases": [],
      "api_key": "gps_lat"
    },
    "gps_lon": {
      "unit": "deg",
      "aliases": {
        "gps_lon": 1,
        "longitude": 1
      },
      "units": {
        "deg": 1
      },
      "exact_aliases": [],
      "api_key": "gps_lon"
    },
    "lap_number": {
      "unit": "-",
      "aliases": {
        "lap": 1,
        "lap_number": 1
      },
      "units": {
        "-": 1
      },
      "exact_aliases": [],
      "api_key": "lap_number"
    },
    "lat_g": {
      "unit": "G",
      "aliases": {
        "a_y": 1,
        "acc_y": 1,
        "ay": 1,
        "ay_chassis": 1,
        "g_force_lat": 1,
        "g_lat": 1,
        "gps_latacc": 1,
        "lat_acc": 1,
        "lat_g": 1,
        "latacc": 1,
        "lataccel": 1,
        "lateral_acc": 1,
        "lateral_g": 1,
        "latg": 1
      },
      "units": {
        "G": 1
      },
      "exact_aliases": [],
      "api_key": "lat_g"
    },
    "long_g": {
      "unit": "G",
      "aliases": {
        "a_x": 1,
        "acc_x": 1,
        "ax": 1,
        "ax_chassis": 1,
        "g_force_long": 1,
        "g_lon": 1,
        "gps_lonacc": 1,
        "inlineacc": 1,
        "lon_g": 1,
        "lonacc": 1,
        "lonaccel": 1,
        "long_acc": 1,
        "long_g": 1,
        "longaccel": 1,
        "longg": 1,
        "longitudinal": 1,
        "longitudinal_acc": 1,
        "longitudinal_g": 1
      },
      "units": {
        "G": 1
      },
      "exact_aliases": [],
      "api_key": "long_g"
    },
    "p_tire_fl": {
      "unit": "bar",
      "aliases": {
        "tire_pres_fl": 1
      },
      "units": {
        "bar": 1
      },
      "exact_aliases": [],
      "api_key": "p_tire_fl"
    },
    "p_tire_fr": {
      "unit": "bar",
      "aliases": {
        "tire_pres_fr": 1
      },
      "units": {
        "bar": 1
      },
      "exact_aliases": [],
      "api_key": "p_tire_fr"
    },
    "p_tire_rl": {
      "unit": "bar",
      "aliases": {
        "tire_pres_rl": 1
      },
      "units": {
        "bar": 1
      },
      "exact_aliases": [],
      "api_key": "p_tire_rl"
    },
    "p_tire_rr": {
      "unit": "bar",
      "aliases": {
        "tire_pres_rr": 1
      },
      "units": {
        "bar": 1
      },
      "exact_aliases": [],
      "api_key": "p_tire_rr"
    },
    "pitch_rate": {
      "unit": "deg/s",
      "aliases": {
        "pitch_rate": 1
      },
      "units": {
        "deg/s": 1
      },
      "exact_aliases": [],
      "api_key": "pitch_rate"
    },
    "rh_fl": {
      "unit": "mm",
      "aliases": {
        "laser_rh_fl": 1,
        "rh_fl": 1,
        "ride_height_fl": 1,
        "rideheight_fl": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "rh_fl"
    },
    "rh_fr": {
      "unit": "mm",
      "aliases": {
        "laser_rh_fr": 1,
        "rh_fr": 1,
        "ride_height_fr": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "rh_fr"
    },
    "rh_rl": {
      "unit": "mm",
      "aliases": {
        "laser_rh_rl": 1,
        "rh_rl": 1,
        "ride_height_rl": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "rh_rl"
    },
    "rh_rr": {
      "unit": "mm",
      "aliases": {
        "laser_rh_rr": 1,
        "rh_rr": 1,
        "ride_height_rr": 1
      },
      "units": {
        "mm": 1
      },
      "exact_aliases": [],
      "api_key": "rh_rr"
    },
    "roll_rate": {
      "unit": "deg/s",
      "aliases": {
        "roll_rate": 1
      },
      "units": {
        "deg/s": 1
      },
      "exact_aliases": [],
      "api_key": "roll_rate"
    },
    "rpm": {
      "unit": "rpm",
      "aliases": {
        "engine_rpm": 1,
        "engine_speed": 1,
        "enginerpm": 1,
        "n_engine": 1,
        "nmot": 1,
        "rpm": 1
      },
      "units": {
        "rpm": 1
      },
      "exact_aliases": [],
      "api_key": "rpm"
    },
    "sector": {
      "unit": "-",
      "aliases": {
        "sector": 1
      },
      "units": {
        "-": 1
      },
      "exact_aliases": [],
      "api_key": "sector"
    },
    "speed": {
      "unit": "m/s",
      "aliases": {
        "gps_speed": 1,
        "ground_speed": 1,
        "speed": 1,
        "speed_km_h": 0.2777777777777778,
        "speed_kmh": 0.2777777777777778,
        "speed_mph": 0.44704,
        "v_car": 1,
        "v_kph": 0.2777777777777778,
        "v_x": 1,
        "vx": 1,
        "vx_car": 1
      },
      "units": {
        "km/h": 0.2777777777777778,
        "m/s": 1,
        "mph": 0.44704
      },
      "exact_aliases": [
        "v"
      ],
      "api_key": "speed"
    },
    "steer_deg": {
      "unit": "deg",
      "aliases": {
        "delta_sw": 1,
        "steer": 1,
        "steer_angle": 1,
        "steer_deg": 1,
        "steering": 1,
        "steering_angle": 1,
        "str_wheel_ang": 1
      },
      "units": {
        "deg": 1
      },
      "exact_aliases": [],
      "api_key": "steer_deg"
    },
    "t_tire_fl": {
      "unit": "°C",
      "aliases": {
        "tire_temp_fl": 1,
        "tyre_temp_fl": 1
      },
      "units": {
        "°C": 1
      },
      "exact_aliases": [],
      "api_key": "t_tire_fl"
    },
    "t_tire_fr": {
      "unit": "°C",
      "aliases": {
        "tire_temp_fr": 1,
        "tyre_temp_fr": 1
      },
      "units": {
        "°C": 1
      },
      "exact_aliases": [],
      "api_key": "t_tire_fr"
    },
    "t_tire_rl": {
      "unit": "°C",
      "aliases": {
        "tire_temp_rl": 1,
        "tyre_temp_rl": 1
      },
      "units": {
        "°C": 1
      },
      "exact_aliases": [],
      "api_key": "t_tire_rl"
    },
    "t_tire_rr": {
      "unit": "°C",
      "aliases": {
        "tire_temp_rr": 1,
        "tyre_temp_rr": 1
      },
      "units": {
        "°C": 1
      },
      "exact_aliases": [],
      "api_key": "t_tire_rr"
    },
    "throttle_pct": {
      "unit": "%",
      "aliases": {
        "ath": 1,
        "pedal_gas": 1,
        "throttle": 1,
        "throttle_pos": 1,
        "tps": 1
      },
      "units": {
        "%": 1
      },
      "exact_aliases": [],
      "api_key": "throttle_pct"
    },
    "time": {
      "unit": "s",
      "aliases": {
        "sec": 1,
        "seconds": 1,
        "t_abs": 1,
        "time": 1,
        "time_s": 1,
        "timestamp": 1
      },
      "units": {
        "s": 1
      },
      "exact_aliases": [
        "t"
      ],
      "api_key": "time"
    },
    "vert_g": {
      "unit": "G",
      "aliases": {
        "a_z": 1,
        "acc_z": 1,
        "az": 1,
        "az_chassis": 1,
        "g_force_vert": 1,
        "g_vert": 1,
        "heave_acc": 1,
        "heave_accel": 1,
        "vert_acc": 1,
        "vert_g": 1,
        "vertacc": 1,
        "vertaccel": 1,
        "vertical_acc": 1
      },
      "units": {
        "G": 1
      },
      "exact_aliases": [],
      "api_key": "vert_g"
    },
    "wsp_fl": {
      "unit": "m/s",
      "aliases": {
        "can_wheelspeed_fl": 1,
        "wheel_speed_fl": 1,
        "wheelspeed_fl": 1,
        "wsp_fl": 1
      },
      "units": {
        "m/s": 1
      },
      "exact_aliases": [],
      "api_key": "wsp_fl"
    },
    "wsp_fr": {
      "unit": "m/s",
      "aliases": {
        "can_wheelspeed_fr": 1,
        "wheel_speed_fr": 1,
        "wheelspeed_fr": 1,
        "wsp_fr": 1
      },
      "units": {
        "m/s": 1
      },
      "exact_aliases": [],
      "api_key": "wsp_fr"
    },
    "wsp_rl": {
      "unit": "m/s",
      "aliases": {
        "can_wheelspeed_rl": 1,
        "wheel_speed_rl": 1,
        "wheelspeed_rl": 1,
        "wsp_rl": 1
      },
      "units": {
        "m/s": 1
      },
      "exact_aliases": [],
      "api_key": "wsp_rl"
    },
    "wsp_rr": {
      "unit": "m/s",
      "aliases": {
        "can_wheelspeed_rr": 1,
        "wheel_speed_rr": 1,
        "wheelspeed_rr": 1,
        "wsp_rr": 1
      },
      "units": {
        "m/s": 1
      },
      "exact_aliases": [],
      "api_key": "wsp_rr"
    },
    "yaw_rate": {
      "unit": "deg/s",
      "aliases": {
        "gyro_z": 1,
        "omega_z": 57.29577951308232,
        "w_z": 1,
        "yaw": 1,
        "yaw_rate": 1,
        "yawrate": 1
      },
      "units": {
        "deg/s": 1,
        "rad/s": 57.29577951308232
      },
      "exact_aliases": [],
      "api_key": "yaw_rate"
    }
  }
};

export default CONTRACT;
