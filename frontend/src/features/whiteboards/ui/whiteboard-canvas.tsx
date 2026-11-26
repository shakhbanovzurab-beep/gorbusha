"use client";

import "@excalidraw/excalidraw/index.css";
import "./whiteboard-theme.css";

import { useEffect, useRef } from "react";

import { CaptureUpdateAction, Excalidraw, getSceneVersion, MainMenu, reconcileElements } from "@excalidraw/excalidraw";
import type { RemoteExcalidrawElement } from "@excalidraw/excalidraw/data/reconcile";
import type { OrderedExcalidrawElement } from "@excalidraw/excalidraw/element/types";
import type {
  AppState,
  BinaryFileData,
  BinaryFiles,
  Collaborator,
  ExcalidrawImperativeAPI,
  SocketId,
} from "@excalidraw/excalidraw/types";

import { usePreferencesStore } from "@/features/preferences/model/preferences-provider";
import { useUiLanguage } from "@/hooks/use-ui-language";

import type { Scene } from "../domain/contract";
import { canvasLanguage } from "../domain/languages";
import type { SessionState } from "../model/scene";
import type { WhiteboardSession } from "../model/session";
import { WhiteboardTools } from "./whiteboard-tools";

const GRID_UNITS = 20;
const GRID_MIN_PX = 12;

const elementsOf = (scene: Scene) => scene.elements as unknown as readonly OrderedExcalidrawElement[];
const filesOf = (scene: Scene) => Object.values(scene.files) as unknown as BinaryFileData[];

function merge(api: ExcalidrawImperativeAPI, scene: Scene) {
  const files = filesOf(scene);
  if (files.length > 0) api.addFiles(files);
  const remote = elementsOf(scene) as readonly RemoteExcalidrawElement[];
  const merged = reconcileElements(api.getSceneElementsIncludingDeleted(), remote, api.getAppState());
  api.updateScene({ elements: merged, captureUpdate: CaptureUpdateAction.NEVER });
}

function placeGrid(surface: HTMLElement, scrollX: number, scrollY: number, zoom: number) {
  let step = GRID_UNITS * zoom;
  while (step < GRID_MIN_PX) step *= 5;
  surface.style.setProperty("--whiteboard-grid-step", `${step}px`);
  surface.style.setProperty("--whiteboard-grid-x", `${(scrollX * zoom) % step}px`);
  surface.style.setProperty("--whiteboard-grid-y", `${(scrollY * zoom) % step}px`);
}

export function WhiteboardCanvas({
  initial,
  session,
  title,
  readOnly,
  save,
  state,
}: {
  initial: Scene;
  session: WhiteboardSession;
  title: string;
  readOnly: boolean;
  save: string;
  state: SessionState;
}) {
  const language = useUiLanguage();
  const theme = usePreferencesStore((state) => state.resolvedThemeMode);
  const container = useRef<HTMLDivElement>(null);
  const apiRef = useRef<ExcalidrawImperativeAPI | null>(null);
  const known = useRef<number | null>(null);
  const scene = initial;

  useEffect(() => {
    const api = apiRef.current;
    if (!api) return;
    const stop = session.onRemote((next) => merge(api, next));
    return () => {
      stop();
    };
  }, [session]);

  useEffect(() => {
    apiRef.current?.updateScene({
      collaborators: new Map<SocketId, Collaborator>(
        state.cursors
          .filter((cursor) => cursor.identity !== state.self)
          .map((cursor) => [
            cursor.identity as SocketId,
            {
              username: cursor.name,
              pointer: { x: cursor.x, y: cursor.y, tool: "pointer" },
            },
          ]),
      ),
    });
  }, [state.cursors, state.self]);

  function changed(elements: readonly OrderedExcalidrawElement[], state: AppState, files: BinaryFiles) {
    const api = apiRef.current;
    if (readOnly || !api) return;
    if (state.openSidebar?.tab === "library") api.updateScene({ appState: { openSidebar: null } });
    const version = getSceneVersion(elements);
    if (version === known.current) return;
    known.current = version;
    session.change({
      elements: elements as unknown as Record<string, unknown>[],
      files: files as unknown as Record<string, Record<string, unknown>>,
      version: 0,
      updated_at: null,
    });
  }

  return (
    <div ref={container} className="whiteboard-surface size-full">
      <Excalidraw
        name="Gorbusha"
        excalidrawAPI={(api) => {
          apiRef.current = api;
          known.current = getSceneVersion(elementsOf(scene));
          merge(api, scene);
        }}
        initialData={{
          elements: elementsOf(scene),
          files: scene.files as unknown as BinaryFiles,
          appState: { viewBackgroundColor: "transparent" },
        }}
        langCode={canvasLanguage(language)}
        theme={theme}
        viewModeEnabled={readOnly}
        isCollaborating
        aiEnabled={false}
        onChange={changed}
        onScrollChange={(scrollX, scrollY, zoom) => {
          if (container.current) placeGrid(container.current, scrollX, scrollY, zoom.value);
        }}
        onPointerUpdate={({ pointer }) => session.pointer(pointer.x, pointer.y)}
        renderTopRightUI={() => (
          <WhiteboardTools editor={apiRef.current} title={title} save={save} container={container} />
        )}
        UIOptions={{
          canvasActions: {
            loadScene: false,
            saveToActiveFile: false,
            export: false,
            saveAsImage: false,
            clearCanvas: false,
            changeViewBackgroundColor: false,
            toggleTheme: null,
          },
        }}
      >
        <MainMenu>
          <MainMenu.DefaultItems.SearchMenu />
        </MainMenu>
      </Excalidraw>
    </div>
  );
}
