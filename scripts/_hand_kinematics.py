"""Independent hand calculation of camber for a planar double wishbone (stdlib only).

Used by the audit harnesses as a reference that does not depend on either kinematics backend.
Convention: camber is the lean of the upright from vertical, positive when the top leans
outboard (+y), so a short upper arm gives negative camber in bump.
"""
import math


def hand_camber_deg(hp: dict, dz_mm: float) -> float:
    cu = (hp["chassis_upper_front"][1], hp["chassis_upper_front"][2])
    cl = (hp["chassis_lower_front"][1], hp["chassis_lower_front"][2])
    uu = (hp["upright_upper"][1], hp["upright_upper"][2])
    ul = (hp["upright_lower"][1], hp["upright_lower"][2])
    wc = (hp["wheel_center"][1], hp["wheel_center"][2])
    # Front and rear pivots share y and z, so the arm hinges about an axis along x and the
    # planar arm length is the y-z distance from that axis to the ball joint.
    l_up = math.hypot(uu[0] - cu[0], uu[1] - cu[1])
    l_lo = math.hypot(ul[0] - cl[0], ul[1] - cl[1])
    h = math.hypot(uu[0] - ul[0], uu[1] - ul[1])
    th0 = math.atan2(uu[0] - ul[0], uu[1] - ul[1])
    off = (wc[0] - ul[0], wc[1] - ul[1])
    phi0 = math.atan2(ul[1] - cl[1], ul[0] - cl[0])

    def solve_upright(phi):
        lo = (cl[0] + l_lo * math.cos(phi), cl[1] + l_lo * math.sin(phi))

        def err(th):
            return math.hypot(lo[0] + h * math.sin(th) - cu[0], lo[1] + h * math.cos(th) - cu[1]) - l_up

        a, b = th0 - 0.3, th0 + 0.3
        for _ in range(200):
            m = (a + b) / 2
            if err(a) * err(m) <= 0:
                b = m
            else:
                a = m
        th = (a + b) / 2
        d = th - th0
        wz = lo[1] + off[1] * math.cos(d) - off[0] * math.sin(d)
        return th, wz

    target = wc[1] + dz_mm
    a, b = phi0 - 0.3, phi0 + 0.3
    fa = solve_upright(a)[1] - target
    for _ in range(200):
        m = (a + b) / 2
        fm = solve_upright(m)[1] - target
        if fa * fm <= 0:
            b = m
        else:
            a, fa = m, fm
    th, _ = solve_upright((a + b) / 2)
    return math.degrees(th - th0)
