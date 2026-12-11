"use client";

import { createPollingResource } from "@/lib/polling-resource";

import { aiModelsApi } from "../api/ai-models-api";

export const aiModelsResource = createPollingResource(aiModelsApi.list);
