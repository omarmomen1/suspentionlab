import type { Metadata } from "next";
import { ParameterTrustMap } from "../../components/engineering/ParameterTrustMap";

export const metadata: Metadata = {
  title: "Parameter Trust Map — SuspensionLab PRO",
  description:
    "Authoritative provenance-aware parameter trust layer connecting engineering parameters to supporting evidence and validation history.",
};

export default function ParameterTrustPage() {
  return (
    <ParameterTrustMap />
  );
}
