import Link from "next/link";

export const metadata = { title: "Page not found | SuspensionLab Pro" };

export default function NotFound() {
  return (
    <main id="main-content" className="flex flex-col items-center justify-center min-h-screen p-4 text-center">
      <p className="text-xs font-bold uppercase tracking-wider text-zinc-500 mb-2">404</p>
      <h1 className="text-2xl font-bold text-white mb-3">That page does not exist</h1>
      <p className="text-zinc-400 max-w-md mb-6">The link may be old or mistyped. Nothing was lost.</p>
      <div className="flex gap-3">
        <Link href="/" className="px-4 py-2 rounded-lg bg-signal text-carbon font-bold text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-white">Go to the dashboard</Link>
        <Link href="/prerace" className="px-4 py-2 rounded-lg border border-white/15 text-gray-200 text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-white">Pre-race brief</Link>
      </div>
    </main>
  );
}
