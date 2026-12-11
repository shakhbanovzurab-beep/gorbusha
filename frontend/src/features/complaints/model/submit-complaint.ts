import { type ComplaintInput, complaintsApi } from "../api/complaints-api";

export type { ComplaintInput };
export const submitComplaint = (input: ComplaintInput) => complaintsApi.create(input);
