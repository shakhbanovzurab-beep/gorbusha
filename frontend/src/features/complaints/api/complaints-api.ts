import { apiClient } from "@/lib/api/app-client";
import { dataOf } from "@/lib/api/client";
import type { components } from "@/lib/api/generated/schema";

export type ComplaintDetail = components["schemas"]["ComplaintDetailOut"];

const headers = () =>
  ({
    "X-Portal-Role": window.location.pathname.startsWith("/store") ? "store" : "supplier",
  }) as const;

export type ComplaintInput = {
  targetType: "supplier" | "store";
  targetId: string;
  reason: string;
  description: string;
  files: File[];
};

export const complaintsApi = {
  create: async (input: ComplaintInput): Promise<ComplaintDetail> => {
    const form = new FormData();
    form.append("target_type", input.targetType);
    form.append("target_id", input.targetId);
    form.append("reason", input.reason);
    form.append("description", input.description);
    for (const file of input.files) form.append("files", file);
    return dataOf(
      apiClient.POST("/v1/complaints", {
        headers: headers(),
        body: form as never,
      }),
    );
  },
};
