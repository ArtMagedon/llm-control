export function formatBytes(value?: number | null): string {
  if (value === undefined || value === null || !Number.isFinite(value)) return "—";
  if (value === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return (value / Math.pow(1024, index)).toFixed(index === 0 ? 0 : 1) + " " + units[index];
}
export function formatAge(seconds?: number | null): string {
  if (seconds === undefined || seconds === null) return "Never";
  if (seconds < 60) return String(seconds) + "s ago";
  if (seconds < 3600) return String(Math.floor(seconds / 60)) + "m ago";
  return String(Math.floor(seconds / 3600)) + "h ago";
}
