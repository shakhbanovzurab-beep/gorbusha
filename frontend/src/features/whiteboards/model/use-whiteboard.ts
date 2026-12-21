"use client";

import { useEffect, useState, useSyncExternalStore } from "react";

import { useQuery } from "@tanstack/react-query";

import { liveDomains } from "@/lib/api/query-domains";

import { whiteboardsApi } from "../api/whiteboards-api";
import type { Scene, Whiteboard } from "../domain/contract";
import { WhiteboardSession } from "./session";

export function useWhiteboards() {
  return useQuery({
    queryKey: ["whiteboards", "list"],
    queryFn: whiteboardsApi.list,
    meta: liveDomains("whiteboards"),
  });
}

export function useWhiteboard(id: string | null) {
  return useQuery({
    queryKey: ["whiteboards", "board", id],
    queryFn: () => whiteboardsApi.scene(id as string),
    enabled: false,
  });
}

export function useWhiteboardSession(boardId: string, accountId: string | null) {
  const [session] = useState(() => new WhiteboardSession(boardId, accountId));
  const state = useSyncExternalStore(session.subscribe, session.snapshot, session.snapshot);
  const [initial, setInitial] = useState<Scene | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let live = true;
    void session
      .start()
      .then((scene) => {
        if (live) setInitial(scene);
      })
      .catch(() => {
        if (live) setError(true);
      });
    return () => {
      live = false;
      session.close();
    };
  }, [session]);

  return { session, state, initial, error };
}

export type { Whiteboard };
