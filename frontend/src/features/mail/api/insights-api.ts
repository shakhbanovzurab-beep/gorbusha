import type { MailInsightsResponse } from "../domain/leo-insights";
import { mailApi } from "./account-mail-api";

/** Leo's reading of the real inbox, in the original screen's contract. */
export const insightsApi = {
  list: async (): Promise<MailInsightsResponse> => {
    const rows = await mailApi.insights(null);
    return {
      insights: rows.map((row) => ({
        mail_id: row.message_id,
        status: "ready",
        triage: row.waiting || row.priority === "high" ? "needs_you" : "fyi",
        next_step: row.next_step,
        summary: row.summary,
        key_points: row.key_points,
        reply_by: row.reply_by,
        draft: row.draft,
        updated_at: new Date().toISOString(),
      })),
    };
  },
};
