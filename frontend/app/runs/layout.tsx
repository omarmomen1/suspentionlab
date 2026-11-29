import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Run registry | SuspensionLab Pro",
  description: "Seal a run so it cannot be edited unnoticed, check a lap-time budget, verify a record.",
};

export default function AeroLayout({ children }: { children: React.ReactNode }) {
  return children;
}
