"""Wave 20: a 500 response must not carry raw exception text (information disclosure)."""
import pathlib
import re

ROUTES = pathlib.Path("src/suspensionlab/backend/api/routes")
BAD = re.compile(r"(500|HTTP_500_INTERNAL_SERVER_ERROR)[^\n]*(\{(str\()?(e|exc|err)\)?\}|str\((e|exc|err)\))")
# Domain errors with deliberately authored messages (reviewed in wave 20).
ALLOW = {"blind_session_routes.py", "solver_interop_routes.py"}


def test_no_500_interpolates_exception_text():
    offenders = []
    for f in ROUTES.glob("*.py"):
        if f.name in ALLOW:
            continue
        for i, line in enumerate(f.read_text().splitlines(), 1):
            if BAD.search(line):
                offenders.append(f"{f.name}:{i}")
    assert not offenders, offenders
