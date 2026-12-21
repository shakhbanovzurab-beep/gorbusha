"use client";

import { createPollingResource } from "@/lib/polling-resource";
import { inDomain } from "@/lib/resource-domains";

import { platformPromptsApi } from "../api/platform-prompts-api";

/** Черновик и действующая версия: читаются при открытии экрана и по просьбе, без опроса. */
export const platformPromptsResource = inDomain(
  "admin-platform-prompts",
  createPollingResource(platformPromptsApi.get),
);
