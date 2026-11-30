import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Stint and fuel | SuspensionLab Pro",
  description: "Lap time by lap from fuel burn and tire wear, and whether one stop beats none.",
};

export default function StintLayout({ children }: { children: React.ReactNode }) {
  return children;
}
