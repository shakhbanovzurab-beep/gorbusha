const LOCAL = /^[\p{L}\p{N}!#$%&'*+/=?^_`{|}~-]+(?:\.[\p{L}\p{N}!#$%&'*+/=?^_`{|}~-]+)*$/u;
const LABEL = /^[\p{L}\p{N}](?:[\p{L}\p{N}-]{0,61}[\p{L}\p{N}])?$/u;
const TOP_LABEL = /^[\p{L}\p{N}](?:[\p{L}\p{N}-]*[\p{L}\p{N}])?$/u;

const MAX_EMAIL = 254;
const MAX_LOCAL = 64;
const MAX_DOMAIN = 253;
const MAX_LABEL = 63;
const MIN_LABELS = 2;

/**
 * Whether the text is an address the server will accept: one @, a local part up to 64
 * characters without leading, trailing or doubled dots, and a domain of at least two
 * labels with no leading or trailing hyphen. Unicode letters are allowed; the server
 * normalises the domain through IDNA.
 */
export function isValidEmail(value: string): boolean {
  const email = value.trim();
  if (email.length < 3 || email.length > MAX_EMAIL || /\s/u.test(email)) return false;
  const at = email.lastIndexOf("@");
  if (at <= 0 || at >= email.length - 1) return false;
  const local = email.slice(0, at);
  const domain = email.slice(at + 1);
  if (local.length > MAX_LOCAL || !LOCAL.test(local)) return false;
  if (domain.length > MAX_DOMAIN) return false;
  const labels = domain.split(".");
  if (labels.length < MIN_LABELS) return false;
  if (!labels.every((label) => label.length <= MAX_LABEL && LABEL.test(label))) return false;
  const top = labels.at(-1) ?? "";
  return top.length >= 2 && TOP_LABEL.test(top);
}
