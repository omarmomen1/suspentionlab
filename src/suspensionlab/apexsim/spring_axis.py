"""Which end of the motion ratio the manifest's rates are measured at.

The manifest carries one spring rate and one damper rate per axle, in N/m and
N*s/m, named ``spring_rate_*_n_per_m`` and ``damper_*_*_n_s_per_m``. They are
rates at the spring seat: the wheel rate a solver needs is that number times the
motion ratio squared, and every consumer converts through :func:`at_the_wheel`
so that no two of them can disagree about the axis again.

They did disagree. ``lap_engine._wheel_rates`` converted the manifest's spring
rate, and ``conservation.run_vehicle_damper_pulse_check`` used the same number as
a wheel rate, so one authored car had two heave stiffnesses: on the GT3 preset
the engine ran 104501 N/m front where the conservation check used 300000 N/m,
a factor of 2.871.

``MANIFEST_SPRING_RATE_AXIS`` is the decision, in one place. It is a modelling
call rather than a convention: set it to ``"wheel"`` and both consumers stop
converting together, which is what
``tests/apexsim/test_spring_rate_axis_is_one_axis.py`` demonstrates. Nothing else
in the tree reads this flag.
"""

from typing import Final

#: The axis the manifest's spring and damper rates are authored on.
#: ``"seat"`` means they are rates at the spring seat and every consumer converts
#: with the motion ratio squared. ``"wheel"`` means they are already rates at the
#: wheel and every consumer uses them as they stand.
MANIFEST_SPRING_RATE_AXIS: Final[str] = "seat"


def at_the_wheel(value: float, motion_ratio: float) -> float:
    """The rate at the wheel that a seat-axis rate and its motion ratio imply.

    ``value`` is a rate at the spring seat in N/m (stiffness) or N*s/m (damping);
    ``motion_ratio`` is damper travel divided by wheel travel, the ratio the rack
    kinematics reports. The arithmetic is the same multiply the lap engine has
    always applied, so a seat-axis manifest produces bit-identical wheel rates.
    """
    if MANIFEST_SPRING_RATE_AXIS == "wheel":
        return float(value)
    if MANIFEST_SPRING_RATE_AXIS != "seat":
        raise ValueError(
            f"MANIFEST_SPRING_RATE_AXIS is {MANIFEST_SPRING_RATE_AXIS!r}; it must be "
            "'seat' or 'wheel' so a consumer knows which axis the manifest is on"
        )
    return float(value) * float(motion_ratio) * float(motion_ratio)
