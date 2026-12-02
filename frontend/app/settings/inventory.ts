import type { StudioItem } from "../../components/studio/viewMode";

/** Settings (app/settings/page.tsx): every section and control, for the drawer. */
const item = (id: string, label: string, kind: StudioItem["kind"], layer: StudioItem["layer"]): StudioItem => ({
  id,
  label,
  kind,
  layer,
});

export const SETTINGS_NUMBERS: StudioItem[] = [
  item("settings.number.plan", "Plan", "number", 1),
  item("settings.number.api_keys", "API keys", "number", 1),
  item("settings.number.sessions", "Active sessions", "number", 1),
];

export const SETTINGS_PANELS: StudioItem[] = [
  item("settings.panel.account", "Account", "panel", 2),
  item("settings.panel.team", "Workspace", "panel", 2),
  item("settings.panel.billing", "Billing", "panel", 2),
  item("settings.panel.api-keys", "API Keys", "panel", 2),
  item("settings.panel.webhooks", "Webhooks", "panel", 2),
  item("settings.panel.security", "Security & Sessions", "panel", 2),
  item("settings.panel.enterprise", "Enterprise & SCIM", "panel", 2),
];

export const SETTINGS_DETAILS: StudioItem[] = [
  item("settings.action.sign_out", "Sign out", "action", 1),
  item("settings.control.license_key", "Activate a license key", "control", 3),
  item("settings.control.create_key", "Create API key", "control", 3),
  item("settings.control.revoke_key", "Revoke API key", "control", 3),
  item("settings.control.revoke_session", "Revoke a session", "control", 3),
  item("settings.detail.scim", "SCIM 2.0 provisioning endpoint", "detail", 3),
  item("settings.detail.saml", "SAML SSO URLs", "detail", 3),
  item("settings.detail.audit_link", "Audit log link", "detail", 3),
];

export const SETTINGS_INVENTORY: StudioItem[] = [...SETTINGS_NUMBERS, ...SETTINGS_PANELS, ...SETTINGS_DETAILS];
