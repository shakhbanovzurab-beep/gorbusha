/** The one phone form the registration collects: a Russian mobile number. */
export const PHONE_PLACEHOLDER = "+7(999)999-99-99";

/**
 * Format a typed or pasted number as `+7(999)999-99-99`. The mask is forgiving: a leading
 * 8 or 7 is the country code, the rest is at most ten national digits.
 */
export function formatPhone(value: string): string {
  let digits = value.replace(/\D/g, "");
  if (digits.startsWith("8")) digits = `7${digits.slice(1)}`;
  if (digits.startsWith("7")) digits = digits.slice(1);
  const national = digits.slice(0, 10);
  if (national.length === 0) return digits.length > 0 || value.trim().length > 0 ? "+7" : "";
  let formatted = `+7(${national.slice(0, 3)}`;
  if (national.length >= 3) formatted += ")";
  if (national.length > 3) formatted += national.slice(3, 6);
  if (national.length > 6) formatted += `-${national.slice(6, 8)}`;
  if (national.length > 8) formatted += `-${national.slice(8, 10)}`;
  return formatted;
}

/** Whether the formatted value is a complete Russian number. */
export function isCompletePhone(value: string): boolean {
  const digits = value.replace(/\D/g, "");
  return digits.length === 11 && digits.startsWith("7") && new Set(digits.slice(1)).size > 1;
}
