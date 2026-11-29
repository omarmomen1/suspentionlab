import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "ApexSim 2.0 Studio | SuspensionLab",
  description:
    "Coupled 3D lap solver, Pacejka .tir tire engine, DamperScope conservation audit, Why Chain comparison, and constraint-safe Trackside Setup Card.",
};

export default function ApexSimLayout({ children }: { children: React.ReactNode }) {
  return children;
}
