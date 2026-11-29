# OEM wave 5 — commerce, UX, legal (branch `oem-wave-5-commerce-ux-legal`)

Chained off `oem-wave-4-release-security`. master untouched, nothing pushed, no
frozen physics file touched. Frontend TSX is not compiled here (Antigravity runs
`tsc`, `vitest`, `next build`); the wave is written to strict TS and proven by
structural tests on the promises the copy makes.

| SL | Item | Status | Files changed | Proof test |
|----|------|--------|---------------|------------|
| SL-03 | Honest commercial & checkout wiring | CONFIRMED + fixed | `frontend/app/pricing/page.tsx` | `test_paid_tiers_always_offer_a_real_purchase_path` |
| SL-23/24 | DPA, subprocessors, security, status + support SLO | CONFIRMED + added | `frontend/app/legal/dpa/page.tsx`, `legal/subprocessors/page.tsx`, `legal/security/page.tsx`, `app/status/page.tsx` | `test_legal_and_status_pages_exist_and_are_honest` |
| SL-17 | Status bar middle truncation | CONFIRMED + fixed | `frontend/lib/text.ts`, `frontend/components/TruncatedLabel.tsx`, `frontend/components/WorkspaceStatusBar.tsx` | `test_status_bar_uses_middle_truncation_with_tooltips` |
| SL-18 | /report skeletons, bounded timeout, retry | CONFIRMED + fixed | `frontend/app/report/page.tsx` | `test_report_has_skeletons_and_a_bounded_retry` |
| SL-25 | Contrast, labels, keyboard reachability | PARTIAL — see caveat | `TruncatedLabel.tsx`, `app/legal/*`, `app/status`, `app/pricing` | `test_contact_addresses_use_one_domain`, labels asserted in the truncation test |

## What changed

**SL-03.** Paid tiers no longer dead-end on a Settings self-link. When the
Gumroad URL is configured the buy button is the Gumroad checkout; when it is
not, the tier renders a real invoice/PO request (prefilled mailto to
enterprise@suspensionlab.pro) plus a separate "I already have a license key"
link. A note under the header states that the published price is the list price
and the checkout figure is the one that applies, which removes the
"$79/month vs one-time pay-what-you-want" mismatch risk without claiming a
cadence we cannot verify.

**SL-23/24.** Four new pages. The DPA is labelled a template, not legal advice,
covers roles, data categories, processor obligations, SCC/UK-Addendum transfers
and precedence. The subprocessor list names Vercel, Neon, Google/Groq, Gumroad
and Stripe with purpose, data, region and policy link. Security & Trust links
the existing `/trust` control inventory and adds an explicit "Not claimed"
section: no SOC 2, no ISO 27001, no external pen-test report on file, no
HIPAA/PCI scope, no uptime SLA with credits on self-serve. `/status` probes
`/health` from the browser with an 8 s abort, reports what it can actually see
instead of an invented uptime percentage, and publishes P1/P2/P3 first-response
targets and support hours.

**SL-17.** `middleTruncate()` keeps both ends of an identifier, because end
truncation made "... ARB Test 3" and "... ARB Test 4" identical in the ribbon.
`TruncatedLabel` renders the clipped text with the full value in `title` and
`aria-label`; vehicle, setup and track in the global status bar all use it, and
the expanded Workspace drawer still shows the untruncated names.

**SL-18.** The blocking spinner is gone. `/report` renders section skeletons in
the real layout (`role="status" aria-live="polite"`), and after 12 s it stops
implying the report is about to arrive: it states the delay and offers a retry.

**SL-25.** Contact addresses were spread across three domains
(`@suspensionlab.io`, `.com`, `.pro`); all are now `@suspensionlab.pro`. New and
changed surfaces use `text-gray-300`/`text-zinc-300` on the dark ground instead
of the low-contrast greys, and every truncated identifier carries a title and an
accessible name.

## pytest (exact tail)

```
6 passed in 0.69s
```

## Caveats

- **SL-25 is PARTIAL, deliberately.** The contrast and label work landed on the
  new and touched surfaces; a full AA sweep of every studio screen needs a
  rendered page and a contrast checker, which this sandbox cannot run. It is not
  claimed as complete.
- **SL-23 contact domain.** Standardising on `@suspensionlab.pro` is my call
  from the copy that already uses `https://suspensionlab.pro`. If the real
  mailboxes live on `.io`, the sed needs reversing.
- `/status` reports browser-side reachability only; it is not a server-side
  uptime monitor and the page says so.
