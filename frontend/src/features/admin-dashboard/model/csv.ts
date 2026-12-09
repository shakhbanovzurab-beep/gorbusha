/** A tiny client-side CSV export for the dashboard tables. */
export function downloadCsv(
  name: string,
  headers: string[],
  rows: (string | number | null)[][],
) {
  const quote = (value: string | number | null) => {
    const text = value === null ? "" : String(value).replaceAll('"', '""');
    return /[",\n;]/.test(text) ? `"${text}"` : text;
  };
  const body = [headers, ...rows].map((row) => row.map(quote).join(";")).join("\n");
  const blob = new Blob([`\ufeff${body}\n`], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
}
