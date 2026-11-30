import type { components } from "@/lib/api/generated/schema";

type Schemas = components["schemas"];

export type ComplaintRow = Schemas["ComplaintOut"];
export type ComplaintPage = Schemas["ComplaintPageOut"];
export type ComplaintDetail = Schemas["AdminComplaintDetailOut"];
export type ComplaintEvent = Schemas["ComplaintEventOut"];

export type ComplaintStatus = "new" | "reviewing" | "confirmed" | "rejected" | "closed";
export type ComplaintFilter = ComplaintStatus | "all";
export type TargetFilter = "supplier" | "store" | "all";
export type HistoryKind = "comment" | "request_info" | "warning";
export type SanctionKind = "restrict" | "block" | "unblock";
