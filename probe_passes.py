import sys
sys.path.insert(0, '/tmp/wspa/src')
from suspensionlab.apexsim.lap_engine import ApexLapEngine
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import reference_tracks

tracks = reference_tracks(); tires = reference_tires()
gt3 = vehicle_presets()["preset-gt3-1300kg"]; spa = tracks["ref-spa-francorchamps"]
engine = ApexLapEngine(spa, tires[gt3.tire_front_id], tires[gt3.tire_rear_id], reference_front_kinematics())
engine.solve(gt3)
res = engine.solve(gt3)
print("passes_used", res.passes_used)
print("nodes", spa.node_count)
print("max_passes config", engine.config.max_passes)
print("closure tol", engine.config.closure_tolerance_ms)
