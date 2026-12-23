"use client";

import { createPollingResource } from "@/lib/polling-resource";

import { connectorsApi } from "../api/connectors-api";
export const connectorsResource = createPollingResource(connectorsApi.list);
