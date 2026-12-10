"""The KIT inner-drum dataset is vendored so a tyre model can be checked against
measured force and moment curves. These tests pin what the archive contains, prove the
vendored bytes are the published bytes, and pin the two traps in the format plus the
spread the dataset's own repeat runs show.
"""

import hashlib
import pathlib
import re
import statistics
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
DATA = REPO / "datasets" / "kit_inner_drum_2025"
ARCHIVE = DATA / "archive"
PLOT_DATA = ARCHIVE / "KIT_PLOT_DATA"

sys.path.insert(0, str(REPO / "scripts" / "validation"))

import tydex  # noqa: E402


@pytest.fixture(scope="module")
def files():
    return tydex.read_directory(PLOT_DATA)


def _by(files, system, manoeuvre):
    return [f for f in files if f.system == system and f.manoeuvre == manoeuvre]


def test_archive_holds_the_published_files(files):
    assert len(files) == 60
    assert {f.release for f in files} == {"1.3"}
    assert len(_by(files, "H", "LONG")) + len(_by(files, "H", "SIDE")) + len(_by(files, "H", "COMB")) == 28
    assert len(_by(files, "W", "LONG")) + len(_by(files, "W", "SIDE")) + len(_by(files, "W", "COMB")) == 32
    assert {len(f.channels) for f in files} == {11}
    # The bench deck travels with the data; the simulation folder does not.
    assert (ARCHIVE / "250331 - KIT FAST Tire Tests.pdf").is_file()
    assert not (ARCHIVE / "Slalom course").exists()


def test_vendored_bytes_are_the_published_bytes():
    """Proves nothing rewrote the files, in particular no CRLF-to-LF conversion."""
    recorded = {}
    for line in (DATA / "checksums.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        recorded[name] = digest
    assert len(recorded) == 61
    for name, digest in recorded.items():
        assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == digest, name


def test_trajvelw_units_differ_by_manoeuvre_and_reconcile(files):
    """The label says m/s everywhere; SIDE really is, LONG and COMB are km/h.

    Each file is held to its own wheel speed and slip, so nothing external decides the
    unit. The reader's choice must be the unit that fits the file better than the other
    candidate, which is a comparison between two numbers computed from the same file
    rather than a tolerance someone picked.
    """
    kmh_per_ms = tydex._KMH_PER_MS
    for f in files:
        values, units = tydex.reconcile_trajvelw(f)
        expected_units = "m/s" if f.manoeuvre == "SIDE" else "km/h"
        assert units == expected_units, f"{f.path.name} read as {units}"

        wheel = f.column("WHROTSPD")
        slip = f.column("LONGSLIP")
        raw = f.column("TRAJVELW")
        reference = [
            abs(w) * tydex.ROLLING_RADIUS_M / (1.0 + s / 100.0)
            for w, s in zip(wheel, slip)
            if abs(w) * tydex.ROLLING_RADIUS_M > 1.0 and abs(1.0 + s / 100.0) > 0.2
        ]

        def worst(divisor, raw=raw, reference=reference):
            return max(abs(v / divisor - e) / e for v, e in zip(raw, reference))

        assert (worst(kmh_per_ms) < worst(1.0)) == (units == "km/h"), (
            f"{f.path.name}: {units} does not fit the file better than the other unit "
            f"(m/s {worst(1.0):.1%}, km/h {worst(kmh_per_ms):.1%})"
        )
        divisor = kmh_per_ms if units == "km/h" else 1.0
        assert values == pytest.approx([v / divisor for v in raw])


def test_camber_comes_from_inclangl_not_the_filename(files):
    """The -1G and 1G files are a bench setting, not one degree of camber.

    The code in the name is a bench slot. The angle the file records is compared with
    the code parsed from the same name, so both sides of every comparison come from the
    archive and no constant is chosen to make the point.
    """
    by_name = {f.path.name: f for f in files}
    minus_name = "KIT_SIDE_4FZ000_2P4_12A_-1G_0206_17.TDX"
    zero_name = "KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX"
    plus_name = "KIT_SIDE_4FZ000_2P4_12A_1G_0206_18.TDX"

    def code_deg(name):
        return float(re.search(r"_(-?\d+)G_", name).group(1))

    minus_deg = statistics.mean(tydex.inclination_deg(by_name[minus_name]))
    zero_deg = statistics.mean(tydex.inclination_deg(by_name[zero_name]))
    plus_deg = statistics.mean(tydex.inclination_deg(by_name[plus_name]))

    assert minus_deg < zero_deg < plus_deg
    # The measured angle is an order of magnitude away from the code in both directions,
    # and the zero slot is nearer zero than the code's own magnitude.
    assert abs(minus_deg) > abs(code_deg(minus_name))
    assert abs(plus_deg) > abs(code_deg(plus_name))
    assert abs(zero_deg) < abs(code_deg(minus_name))
    # The same bench step in both directions, so angle over code agrees either way.
    assert minus_deg / code_deg(minus_name) == pytest.approx(
        plus_deg / code_deg(plus_name), rel=0.1
    )


def test_rim_width_disagrees_and_the_reader_refuses_to_pick_one(files):
    h_long = _by(files, "H", "LONG")
    assert {f.constant("RIMWIDTH") for f in h_long} == {"7.5"}
    others = [f for f in files if not (f.system == "H" and f.manoeuvre == "LONG")]
    assert {f.constant("RIMWIDTH") for f in others} == {"6.5"}

    with pytest.raises(tydex.TydexError, match="RIMWIDTH disagrees"):
        tydex.require_consistent_constant(files, "RIMWIDTH")
    assert tydex.require_consistent_constant(h_long, "RIMWIDTH") == "7.5"


def test_h_and_w_are_not_duplicates(files):
    """Same measurement id, different axis system: the lateral force differs."""
    h = {f.path.name: f for f in _by(files, "H", "SIDE")}
    w = {f.path.name: f for f in _by(files, "W", "SIDE")}
    assert set(h) == set(w)
    shared = sorted(set(h) & set(w))
    assert shared
    differing = 0
    for name in shared:
        fy_h = h[name].column("FYH")
        fy_w = w[name].column("FYW")
        if max(abs(a - b) for a, b in zip(fy_h, fy_w)) > 1.0:
            differing += 1
    assert differing == len(shared)


def test_repeat_runs_set_the_tolerance_floor(files):
    """The dataset's own repeatability, measured from its repeat pairs.

    The SIDE sweeps at nominal 0 camber are the only true repeats in the archive. These
    numbers are what the README quotes, so a data change that moves them must be seen.
    """
    by_name = {f.path.name: f for f in _by(files, "H", "SIDE")}
    pairs = {
        "1250": ("KIT_SIDE_1FZ250_2P4_12A_0G_0206_19.TDX", "KIT_SIDE_1FZ250_2P4_12A_0G_0206_20.TDX", 1379.0, 59.0, 20.5, 3.9),
        "4000": ("KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX", "KIT_SIDE_4FZ000_2P4_12A_0G_0206_16.TDX", 3986.0, 96.0, 27.8, 17.4),
        "6000": ("KIT_SIDE_6FZ000_2P4_12A_0G_0206_13.TDX", "KIT_SIDE_6FZ000_2P4_12A_0G_0206_14.TDX", 5693.0, 193.0, 117.8, 15.1),
    }
    for load, (first, second, peak, max_dfy, mean_dfy, max_dmz) in pairs.items():
        a = sorted(zip(by_name[first].column("SLIPANGL"), by_name[first].column("FYH"), by_name[first].column("MZH")))
        b = sorted(zip(by_name[second].column("SLIPANGL"), by_name[second].column("FYH"), by_name[second].column("MZH")))
        assert [round(r[0], 2) for r in a] == [round(r[0], 2) for r in b], load
        dfy = [abs(p[1] - q[1]) for p, q in zip(a, b)]
        dmz = [abs(p[2] - q[2]) for p, q in zip(a, b)]
        observed_peak = max(abs(p[1]) for p in a)
        assert observed_peak == pytest.approx(peak, abs=1.0), load
        assert max(dfy) == pytest.approx(max_dfy, abs=1.0), load
        assert statistics.mean(dfy) == pytest.approx(mean_dfy, abs=0.5), load
        assert max(dmz) == pytest.approx(max_dmz, abs=0.2), load


def _write(tmp_path, name, channels, rows, release="1.3", constants=()):
    header = [
        "**HEADER",
        f"RELEASE   Release of TYDEX-Format                         {release}",
        "",
        "**CONSTANTS",
        *[f"{k}  {k.lower()}  -  {v}" for k, v in constants],
        "",
        "**MEASURCHANNELS",
        *[f"{n}  {n.lower()}  {u}  {s}" for n, u, s in channels],
        "",
        "**MEASURDATA",
        *["  ".join(str(v) for v in row) for row in rows],
        "**END",
        "",
    ]
    path = tmp_path / name
    path.write_text("\r\n".join(header), encoding="utf-8")
    return path


def _channels():
    return [
        ("FYH", "N", 1),
        ("FXH", "N", 1),
        ("FZH", "N", 1),
        ("LONGSLIP", "%", 0.01),
        ("SLIPANGL", "deg", 0.01),
        ("WHROTSPD", "rad/s", 0.01),
        ("TRAJVELW", "m/s", 0.01),
        ("INCLANGL", "deg", 0.01),
    ]


def _row(fy=0, fx=0, fz=4000, slip=0, alpha=0, wheel=7000, traj=2200, incl=0):
    return [fy, fx, fz, slip, alpha, wheel, traj, incl]


def test_reader_reports_a_row_that_does_not_match_its_channels(tmp_path):
    path = _write(tmp_path, "KIT_SIDE_4FZ000_2P4_12A_0G_0206_99.TDX", _channels(), [_row()[:7]])
    with pytest.raises(tydex.TydexError, match="7 values for 8 declared channels"):
        tydex.read(path)


def test_reader_refuses_a_release_it_was_not_written_for(tmp_path):
    path = _write(tmp_path, "KIT_SIDE_4FZ000_2P4_12A_0G_0206_99.TDX", _channels(), [_row()], release="2.0")
    with pytest.raises(tydex.TydexError, match="RELEASE 2.0"):
        tydex.read(path)


def test_reader_refuses_a_trajvelw_in_no_known_unit(tmp_path):
    rows = [_row(wheel=7000, traj=50000)]  # 500 m/s, or 139 m/s read as km/h, against a 21.8 m/s wheel
    path = _write(tmp_path, "KIT_SIDE_4FZ000_2P4_12A_0G_0206_99.TDX", _channels(), rows)
    parsed = tydex.read(path)
    with pytest.raises(tydex.TydexError, match="neither unit reconciles"):
        tydex.reconcile_trajvelw(parsed)


def test_reader_refuses_an_unknown_section(tmp_path):
    path = _write(tmp_path, "KIT_SIDE_4FZ000_2P4_12A_0G_0206_99.TDX", _channels(), [_row()])
    path.write_text(path.read_text(encoding="utf-8").replace("**END", "**TAIL"), encoding="utf-8")
    with pytest.raises(tydex.TydexError, match="unknown section"):
        tydex.read(path)


def test_the_dataset_cannot_reach_a_build():
    """Non-commercial data: no packaging or image step may pick this directory up."""
    pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert 'where = ["src"]' in pyproject
    assert 'include = ["suspensionlab*"]' in pyproject
    for dockerfile in sorted(REPO.glob("Dockerfile*")):
        for line in dockerfile.read_text(encoding="utf-8").splitlines():
            if line.startswith(("COPY ", "ADD ")):
                assert "datasets" not in line, f"{dockerfile.name}: {line}"
    assert not list((REPO / "src").rglob("kit_inner_drum*"))
