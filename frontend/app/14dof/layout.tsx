import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "14-DOF lap | SuspensionLab Pro",
  description: "A short lap on the 14-DOF transient model: unsprung travel, wheel load and body attitude from the solver.",
};

export default function Lap14Layout({ children }: { children: React.ReactNode }) {
  return children;
}
