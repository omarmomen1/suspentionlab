import { StudioItem, StudioItemKind, StudioLayer } from "../studio/viewMode";

export function item(id: string, label: string, kind: StudioItemKind, layer: StudioLayer): StudioItem {
  return { id, label, kind, layer };
}
