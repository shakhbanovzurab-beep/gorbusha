"use client";

import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { aiModelsApi } from "../api/ai-models-api";

export const aiModelsResource = inDomain("admin-ai-models", createPollingResource(aiModelsApi.list));
