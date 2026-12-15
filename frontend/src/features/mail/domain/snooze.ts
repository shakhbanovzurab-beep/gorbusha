/** Когда вернуть письмо: через 3 часа, завтра в 9:00, в понедельник в 9:00. */
export function snoozeOptions(now = new Date()) {
  const inHours = new Date(now.getTime() + 3 * 3_600_000);
  const tomorrow = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1, 9);
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate() + ((8 - now.getDay()) % 7 || 7), 9);
  return [
    { key: "hours", until: inHours },
    { key: "tomorrow", until: tomorrow },
    { key: "nextWeek", until: monday },
  ] as const;
}
