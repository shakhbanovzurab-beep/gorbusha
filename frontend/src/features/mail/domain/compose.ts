import type { Mail } from "./mail";

export type ComposeAttachment = { id: string; name: string };

export type ComposeDraft = {
  to: string;
  cc: string;
  subject: string;
  text: string;
  attachments: ComposeAttachment[];
};

export const emptyCompose = (): ComposeDraft => ({
  to: "",
  cc: "",
  subject: "",
  text: "",
  attachments: [],
});

const quoted = (text: string) =>
  text
    .split("\n")
    .map((line) => `> ${line}`)
    .join("\n");

export const replyCompose = (mail: Mail): ComposeDraft => ({
  to: mail.from.email,
  cc: "",
  subject: mail.subject.toLowerCase().startsWith("re:") ? mail.subject : `Re: ${mail.subject}`,
  text: `\n\n${quoted(mail.body)}`,
  attachments: [],
});

const addresses = (items: { email: string }[], self: string) =>
  [
    ...new Set(
      items
        .map((item) => item.email.trim())
        .filter((email) => email !== "" && email.toLowerCase() !== self.toLowerCase()),
    ),
  ].join(", ");

export const replyAllCompose = (mail: Mail, self: string): ComposeDraft => ({
  to: addresses([mail.from, ...mail.to], self),
  cc: addresses(mail.cc ?? [], self),
  subject: mail.subject.toLowerCase().startsWith("re:") ? mail.subject : `Re: ${mail.subject}`,
  text: `\n\n${quoted(mail.body)}`,
  attachments: [],
});

export const forwardCompose = (mail: Mail): ComposeDraft => ({
  to: "",
  cc: "",
  subject: mail.subject.toLowerCase().startsWith("fwd:") ? mail.subject : `Fwd: ${mail.subject}`,
  text: `\n\n---------- Forwarded message ----------\nFrom: ${mail.from.name} <${mail.from.email}>\nDate: ${mail.receivedAt}\nSubject: ${mail.subject}\n\n${mail.body}`,
  attachments: [],
});
