// Required only for explicitly invoked live tests. No fallback accounts or secrets.
export function requiredEnv(name: string): string {
  const value = process.env[name];
  if (!value) throw new Error(`Missing required live-test environment variable: ${name}`);
  return value;
}
