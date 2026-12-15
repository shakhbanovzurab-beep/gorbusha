import type { components } from "@/lib/api/generated/schema";

type Schemas = components["schemas"];

export type MailMessage = Schemas["MailMessageOut"];
export type MailDetail = Schemas["MailMessageDetailOut"];
export type MailAttachment = Schemas["MailAttachmentOut"];
export type MailFolder = Schemas["MailFolderOut"];
export type MailLabel = Schemas["MailLabelOut"];
export type MailPage = Schemas["MailPageOut"];
export type MailCounts = Schemas["MailCountsOut"];
export type MailDraft = Schemas["MailDraftOut"];
/** Тело черновика: в API поля со значениями по умолчанию необязательны, у редактора они есть всегда. */
export type MailDraftBody = Required<Schemas["MailDraftBody"]>;
export type MailDraftFile = Schemas["MailDraftFileOut"];
export type MailReading = Schemas["MailReadingOut"];
export type MailWaiting = Schemas["MailWaitingOut"];
export type Mailbox = Schemas["MailboxOut"];
export type MailView = Schemas["MailView"];
export type LabelColor = NonNullable<Schemas["MailLabelBody"]["color"]>;
export type FolderIcon = NonNullable<Schemas["MailFolderBody"]["icon"]>;
export type FolderLooks = { name: string; icon: FolderIcon; color: LabelColor; parentId: string | null };
export type MailContact = Schemas["MailContactOut"];
export type ContactOrder = NonNullable<Schemas["ContactOrder"]>;
export type ReplyMode = Schemas["MailReplyBody"]["mode"];
export type RewriteTask = Schemas["MailRewriteBody"]["task"];
export type AttentionAction = Schemas["MailAttentionBody"]["action"];

/** Фильтры списка и поиска; пустые поля не отправляются. */
export type MailFilters = {
  q?: string;
  sender?: string;
  recipient?: string;
  subject?: string;
  after?: string;
  before?: string;
  has_attachments?: boolean;
  unread?: boolean;
  important?: boolean;
};

/** Что показывает средняя колонка: вид боковой панели, папка, метка, черновики или «Ждут вас». */
export type MailPlace =
  | { kind: "view"; view: Exclude<MailView, "folder" | "label"> }
  | { kind: "folder"; folderId: string }
  | { kind: "label"; labelId: string }
  | { kind: "waiting" }
  | { kind: "drafts" };

export type Fact = { kind: string; value: string; context: string };
export type Task = { text: string; due: string; owner?: string };

/** Разбор цепочки Leo. */
export type ThreadAnalysis = {
  summary: string;
  agreements: string[];
  open_questions: string[];
  tasks: Task[];
  facts: Fact[];
  conflicts: string[];
};

/** Разбор документа во вложении. */
export type DocumentAnalysis = { summary: string; key_facts: Fact[]; needs_attention: boolean; why: string };

/** Подробности чтения Leo: пункты, задачи, факты, вопросы и обещания. */
export type ReadingDetails = {
  key_points?: string[];
  tasks?: Task[];
  facts?: Fact[];
  questions?: string[];
  my_commitments?: Task[];
  their_commitments?: Task[];
  reason_code?: string | null;
};
