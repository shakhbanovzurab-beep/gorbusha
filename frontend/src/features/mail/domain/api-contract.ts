export type MailFolder = {
  id: string;
  name: string;
  role: string;
  unread: number;
  total: number;
};

export type MailAddress = { name: string; address: string };

export type MailMessage = {
  id: string;
  folder_id: string;
  subject: string;
  from_name: string;
  from_address: string;
  to: MailAddress[];
  cc: MailAddress[];
  sent_at: string;
  snippet: string;
  seen: boolean;
  starred: boolean;
  has_attachments: boolean;
};

export type MailAttachment = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
};

export type MailDetail = MailMessage & {
  body_text: string;
  body_html: string | null;
  attachments: MailAttachment[];
};

export type SendMail = {
  to: string[];
  cc: string[];
  subject: string;
  text: string;
  html?: string | null;
  attachment_file_ids?: string[];
};

export type Flags = { seen?: boolean; starred?: boolean; deleted?: boolean };

export type MailInsight = {
  summary: string;
  key_points: string[];
  next_step: string | null;
  reply_by: string | null;
  waiting: boolean;
  priority: string;
  labels: string[];
  draft: string | null;
};

export type MailInsightSummary = {
  message_id: string;
  summary: string;
  key_points: string[];
  next_step: string | null;
  reply_by: string | null;
  waiting: boolean;
  priority: string;
  draft: string | null;
};

export type Mailbox = {
  address: string;
  status: string;
  imap_host: string;
  imap_port: number;
  smtp_host: string;
  smtp_port: number;
  last_error: string | null;
};
