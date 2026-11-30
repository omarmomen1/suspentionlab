import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Pre-race brief | SuspensionLab Pro",
  description: "Setup sheet, session comparison and ranked changes with stated confidence.",
};

export default function PreRaceLayout({ children }: { children: React.ReactNode }) {
  return children;
}
