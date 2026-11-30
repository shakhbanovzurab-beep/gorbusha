const momentFormatter = new Intl.DateTimeFormat("ru-RU", { dateStyle: "long", timeStyle: "short" });

/** A complaint timestamp as a person reads it. */
export const moment = (value: string) => momentFormatter.format(new Date(value));

/** A file size in the units the attachments list shows. */
export const size = (bytes: number) =>
  bytes >= 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} МБ` : `${Math.ceil(bytes / 1024)} КБ`;
