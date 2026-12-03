import { describe, it, expect } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * The page and the server must promise the same tier.
 *
 * A page that says PRO while the route carries no plan dependency is the exact
 * shape of the Aug 2 leak: a FREE account could call /api/v1/simulate/full-car
 * and get real results while the page showed a PRO paywall. These tests pin the
 * page side and the route side of each gate together.
 *
 * They fail before the fix: /half-car had no PlanGate at all, and
 * /solver-interop had no PlanGate either, so the page for the ENTERPRISE-gated
 * interop router was open to every signed-in account.
 *
 * The MATLAB button in DataExport.tsx is a browser-side transform: it builds a
 * .m file from results already in the page and never calls the server, so it
 * has no route to agree with. The pricing page sells it at PRO ("PDF Reports,
 * MATLAB data exports"), and PlanGate's own PRO deliverables list names it too,
 * so PRO is the honest tier there and ENTERPRISE would be an unannounced
 * downgrade for paying customers.
 */

const root = join(__dirname, "..");
const repoRoot = join(root, "..");

function read(rel: string): string {
  return readFileSync(join(root, rel), "utf8");
}

function readRepo(rel: string): string {
  return readFileSync(join(repoRoot, rel), "utf8");
}

describe("half-car is a Pro studio", () => {
  it("wraps the page in a PRO plan gate", () => {
    const src = read("app/half-car/page.tsx");
    expect(src).toContain('PlanGate required="PRO"');
  });

  it("and the server refuses a FREE account on the compute route", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/simulate/half_car.py");
    expect(src).toContain("require_plan(PlanTier.PRO)");
  });
});

describe("MATLAB data export stays where the pricing page sells it", () => {
  it("is a PRO feature in the UI", () => {
    const src = read("components/DataExport.tsx");
    expect(src).toContain('required="PRO" compact feature="Export MATLAB"');
  });

  it("is built in the browser, so there is no server route to gate", () => {
    const src = read("components/DataExport.tsx");
    expect(src).not.toContain("fetch(");
    expect(src).not.toContain("/api/v1");
    expect(src).toContain("new Blob([mScript]");
  });
});

describe("the solver interop hub is Enterprise on both sides", () => {
  it("wraps the page in an ENTERPRISE plan gate", () => {
    const src = read("app/solver-interop/page.tsx");
    expect(src).toContain('PlanGate required="ENTERPRISE"');
    expect(src).toContain("<SolverInteropWorkspace />");
  });

  it("and the router behind it refuses anything below ENTERPRISE", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/solver_interop_routes.py");
    expect(src).toContain("require_plan(PlanTier.ENTERPRISE)");
    expect(src).toMatch(/APIRouter\([\s\S]*dependencies=\[Depends\(require_plan\(PlanTier\.ENTERPRISE\)\)\]/);
  });
});

describe("the CAE deck exchange is Enterprise on both sides", () => {
  it("gates the page at ENTERPRISE", () => {
    expect(read("app/cae/page.tsx")).toContain('PlanGate required="ENTERPRISE"');
  });

  it("and the whole cae router refuses anything below ENTERPRISE", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/cae_routes.py");
    expect(src).toMatch(/APIRouter\([\s\S]*dependencies=\[Depends\(require_plan\(PlanTier\.ENTERPRISE\)\)\]/);
  });
});

describe("the Pareto optimizer is Pro on both sides", () => {
  it("gates the optimize page at PRO", () => {
    expect(read("app/optimize/page.tsx")).toContain('PlanGate required="PRO"');
  });

  it("and batch-optimize carries the PRO dependency", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/experiment_routes.py");
    expect(src).toContain('@router.post("/batch-optimize", dependencies=_PRO_ONLY)');
  });
});

describe("the PDF report surface is Pro on both sides", () => {
  it("gates the export button at PRO", () => {
    expect(read("components/PDFExport.tsx")).toContain('PlanGate required="PRO"');
  });

  it("and every report route the button reaches carries PRO", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/report_routes.py");
    for (const route of [
      '@router.post("/iso2631", response_class=Response, dependencies=[Depends(require_plan(PlanTier.PRO))])',
      '@router.post("/decision_report", response_class=Response, dependencies=[Depends(require_plan(PlanTier.PRO))])',
      '@router.get("/hydrate/{run_id_or_label}", dependencies=[Depends(require_plan(PlanTier.PRO))])',
      '@router.get("/record/{report_id_or_token}", dependencies=[Depends(require_plan(PlanTier.PRO))])',
      '"/create_from_run", dependencies=[Depends(require_plan(PlanTier.PRO))]',
    ]) {
      expect(src).toContain(route);
    }
  });
});

describe("Engineering Memory is Enterprise on both sides", () => {
  it("gates the page at ENTERPRISE", () => {
    expect(read("app/engineering-memory/page.tsx")).toContain('PlanGate required="ENTERPRISE"');
  });

  it("and the timeline and decision router refuses anything below ENTERPRISE", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/decision_routes.py");
    expect(src).toMatch(/APIRouter\([\s\S]*dependencies=\[Depends\(require_plan\(PlanTier\.ENTERPRISE\)\)\]/);
  });
});

describe("the AI Engineer is Pro on both sides", () => {
  it("gates the page at PRO", () => {
    expect(read("app/ai-engineer/page.tsx")).toContain('PlanGate required="PRO"');
  });

  it("and chat plus tool execution carry the PRO dependency", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/ai_engineer_routes.py");
    expect(src).toContain('@router.post("/chat", response_model=AIChatResponse, dependencies=_PRO_ONLY)');
    expect(src).toContain('@router.post("/tools/execute", dependencies=_PRO_ONLY)');
    expect(src).toContain('@router.get("/tools")');
  });
});

describe("the experiment lab is Pro on both sides", () => {
  it("gates the page at PRO", () => {
    expect(read("app/experiment/page.tsx")).toContain('PlanGate required="PRO"');
  });

  it("and running an experiment carries the PRO dependency", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/experiment_routes.py");
    expect(src).toContain('@router.post("/run", status_code=status.HTTP_201_CREATED, dependencies=_PRO_ONLY)');
  });
});

describe("the 14-DOF setup engineering surface is Pro on both sides", () => {
  it("gates the page at PRO", () => {
    expect(read("app/setup-engineering/page.tsx")).toContain('PlanGate required="PRO"');
  });

  it("and every route that executes the engine carries PRO", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/setup_engineering_routes.py");
    for (const route of ['"/simulate"', '"/validate-holdout"', '"/execute-workflow"']) {
      expect(src).toContain(`@router.post(${route}, dependencies=_PRO_ONLY)`);
    }
  });
});

describe("server and page agree, route by route", () => {
  const cases: Array<[string, string, string]> = [
    ["app/full-car/page.tsx", 'PlanGate required="PRO"', "src/suspensionlab/backend/api/routes/simulate/full_car.py"],
    ["app/half-car/page.tsx", 'PlanGate required="PRO"', "src/suspensionlab/backend/api/routes/simulate/half_car.py"],
    ["app/handling/page.tsx", 'PlanGate required="PRO"', "src/suspensionlab/backend/api/routes/simulate/handling.py"],
    ["app/14dof/page.tsx", 'PlanGate required="PRO"', "src/suspensionlab/backend/api/routes/lap_sim_routes.py"],
  ];

  for (const [page, gate, server] of cases) {
    it(`${page} carries a PRO gate on both sides`, () => {
      expect(read(page)).toContain(gate);
      expect(readRepo(server)).toContain("require_plan(PlanTier.PRO)");
    });
  }

  it("the interop router is ENTERPRISE, not open", () => {
    const src = readRepo("src/suspensionlab/backend/api/routes/solver_interop_routes.py");
    expect(src).toContain("require_plan(PlanTier.ENTERPRISE)");
  });

  it("report creation is PRO on the server, matching the export button", () => {
    const server = readRepo("src/suspensionlab/backend/api/routes/report_routes.py");
    expect(server).toContain('"/create_from_run", dependencies=[Depends(require_plan(PlanTier.PRO))]');
    expect(read("components/PDFExport.tsx")).toContain('required="PRO"');
  });
});
