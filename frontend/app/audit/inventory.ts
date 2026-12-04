import type { StudioItem } from "../../components/studio/viewMode";
import { item } from "../../components/records/items";

/** audit (app/audit/page.tsx): the whole page inventory, for the studio drawer and the inventory checklist. */
export const AUDIT_PANELS: StudioItem[] = [item("audit.panel.ledger", "Audit ledger", "panel", 1)];

export const AUDIT_INVENTORY: StudioItem[] = [
  item("audit.number.blocks", "Ledger depth", "number", 1),
  item("audit.number.showing", "Entries shown", "number", 1),
  item("audit.number.verified", "Last verified", "number", 1),
  item("audit.number.categories", "Entries by category", "number", 2),
  item("audit.action.verify", "Verify chain", "action", 1),
  item("audit.action.csv", "Export CSV", "action", 1),
  item("audit.action.json", "Export verified JSON", "action", 1),
  item("audit.control.filters", "Search and filters", "control", 1),
  item("audit.detail.inspect", "Inspect an entry (canonical envelope, metadata)", "detail", 2),
  ...AUDIT_PANELS,
];
