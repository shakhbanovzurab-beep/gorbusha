import { type ComplaintInput, complaintsApi } from "../api/complaints-api";

export const submitComplaint = (input: ComplaintInput) => complaintsApi.create(input);
