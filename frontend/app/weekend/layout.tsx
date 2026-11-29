import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Weekend plan | SuspensionLab Pro",
  description: "Setup picks for quali, race and wet, and the best changes per garage minute.",
};

export default function AeroLayout({ children }: { children: React.ReactNode }) {
  return children;
}
