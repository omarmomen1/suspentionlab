import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Tyre load sensitivity | SuspensionLab Pro",
  description: "How much axle grip a load transfer costs, from your own tyre curve.",
};

export default function AeroLayout({ children }: { children: React.ReactNode }) {
  return children;
}
