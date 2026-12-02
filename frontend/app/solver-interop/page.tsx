"use client";

import React from "react";
import { SolverInteropWorkspace } from "../../components/engineering/SolverInteropWorkspace";
import PlanGate from "../../components/PlanGate";

export default function SolverInteropPage() {
  return (
    <main className="min-h-screen bg-slate-950">
      <PlanGate required="ENTERPRISE" feature="Solver Interoperability Hub">
        <SolverInteropWorkspace />
      </PlanGate>
    </main>
  );
}
