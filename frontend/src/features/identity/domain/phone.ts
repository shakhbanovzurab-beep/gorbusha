/** The mask the registration shows and the server stores: a Russian mobile number. */
export const PHONE_MASK = "+7 (000) 000-00-00";

/** Whether the value has all eleven digits and a real subscriber number. */
export function isCompletePhone(value: string): boolean {
  const digits = value.replace(/\D/g, "");
  return digits.length === 11 && digits.startsWith("7") && new Set(digits.slice(1)).size > 1;
}
