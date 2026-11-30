import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Aero map | SuspensionLab Pro",
  description: "Your ride-height aero map as a surface, with the operating points you care about.",
};

export default function AeroLayout({ children }: { children: React.ReactNode }) {
  return children;
}
