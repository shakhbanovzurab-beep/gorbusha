"use client";

import { type ReactNode, useEffect, useRef } from "react";

import type { EditorView } from "@codemirror/view";
import { tags } from "@lezer/highlight";
import { Play } from "lucide-react";

import { Button } from "@/components/ui/button";

import { SQL_SCHEMA } from "../domain/sql-schema";

interface SqlEditorProps {
  value: string;
  onChange: (value: string) => void;
  onRun: () => void;
  /** An action in the editor's toolbar, left of Run. */
  action?: ReactNode;
}

/** CodeMirror грузится одним отдельным чанком: редактор не входит в основной бандл страницы. */
const loadCodeMirror = () =>
  Promise.all([
    import("@codemirror/autocomplete"),
    import("@codemirror/commands"),
    import("@codemirror/lang-sql"),
    import("@codemirror/language"),
    import("@codemirror/state"),
    import("@codemirror/view"),
  ]);

const SCHEMA = Object.fromEntries(SQL_SCHEMA.map((table) => [table.name, table.columns.map((column) => column.name)]));

/** A VS Code-like SQL editor: PostgreSQL highlighting, keyword/column completion and Mod-Enter to run. */
export function SqlEditor({ value, onChange, onRun, action }: SqlEditorProps) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const change = useRef(onChange);
  const run = useRef(onRun);
  const initial = useRef(value);

  useEffect(() => {
    change.current = onChange;
  }, [onChange]);

  useEffect(() => {
    run.current = onRun;
  }, [onRun]);

  useEffect(() => {
    if (!host.current) return;
    let created: EditorView | null = null;
    let cancelled = false;

    void (async () => {
      let modules: Awaited<ReturnType<typeof loadCodeMirror>>;
      try {
        modules = await loadCodeMirror();
      } catch {
        // Без CodeMirror остаётся пустая область: страница продолжает работать.
        return;
      }
      const [
        { autocompletion, closeBrackets },
        { defaultKeymap, history, historyKeymap, indentWithTab },
        { PostgreSQL, sql },
        { bracketMatching, HighlightStyle, syntaxHighlighting },
        { EditorState },
        {
          drawSelection,
          dropCursor,
          EditorView,
          highlightActiveLine,
          highlightActiveLineGutter,
          keymap,
          lineNumbers,
          rectangularSelection,
        },
      ] = modules;
      if (cancelled || !host.current) return;

      const highlight = HighlightStyle.define([
        { tag: tags.keyword, color: "var(--syntax-keyword)", fontWeight: "500" },
        { tag: tags.string, color: "var(--syntax-string)" },
        { tag: [tags.number, tags.bool, tags.null], color: "var(--syntax-number)" },
        { tag: tags.comment, color: "var(--syntax-comment)", fontStyle: "italic" },
        { tag: [tags.operator, tags.punctuation], color: "var(--syntax-operator)" },
        { tag: tags.variableName, color: "var(--foreground)" },
      ]);
      const theme = EditorView.theme({
        "&": { height: "100%", backgroundColor: "transparent", color: "var(--foreground)", fontSize: "13px" },
        ".cm-scroller": {
          fontFamily: "var(--font-mono), ui-monospace, SFMono-Regular, Menlo, monospace",
          lineHeight: "1.6",
          overflow: "auto",
        },
        ".cm-content": { padding: "12px 0", caretColor: "var(--foreground)" },
        ".cm-gutters": { backgroundColor: "transparent", color: "var(--muted-foreground)", border: "none" },
        ".cm-activeLine": { backgroundColor: "color-mix(in oklch, var(--foreground) 5%, transparent)" },
        ".cm-activeLineGutter": { backgroundColor: "transparent", color: "var(--foreground)" },
        "&.cm-focused": { outline: "none" },
        ".cm-selectionBackground, &.cm-focused .cm-selectionBackground, ::selection": {
          backgroundColor: "color-mix(in oklch, var(--primary) 20%, transparent)",
        },
        ".cm-cursor, .cm-dropCursor": { borderLeftColor: "var(--foreground)" },
        ".cm-tooltip": {
          backgroundColor: "var(--popover)",
          color: "var(--popover-foreground)",
          border: "1px solid var(--border)",
          borderRadius: "8px",
          overflow: "hidden",
        },
        ".cm-tooltip-autocomplete > ul > li[aria-selected]": {
          backgroundColor: "var(--accent)",
          color: "var(--accent-foreground)",
        },
      });

      created = new EditorView({
        state: EditorState.create({
          doc: initial.current,
          extensions: [
            lineNumbers(),
            highlightActiveLineGutter(),
            highlightActiveLine(),
            drawSelection(),
            dropCursor(),
            rectangularSelection(),
            history(),
            bracketMatching(),
            closeBrackets(),
            autocompletion({ activateOnTyping: true }),
            sql({
              dialect: PostgreSQL,
              schema: SCHEMA,
              defaultTable: "products",
              upperCaseKeywords: true,
            }),
            syntaxHighlighting(highlight),
            keymap.of([
              {
                key: "Mod-Enter",
                run: () => {
                  run.current();
                  return true;
                },
              },
              ...defaultKeymap,
              ...historyKeymap,
              indentWithTab,
            ]),
            EditorView.updateListener.of((update) => {
              if (update.docChanged) change.current(update.state.doc.toString());
            }),
            theme,
          ],
        }),
        parent: host.current,
      });
      view.current = created;
    })();

    return () => {
      cancelled = true;
      created?.destroy();
      view.current = null;
    };
  }, []);

  useEffect(() => {
    const current = view.current;
    if (!current) return;
    if (current.state.doc.toString() !== value) {
      current.dispatch({ changes: { from: 0, to: current.state.doc.length, insert: value } });
    }
  }, [value]);

  return (
    <div className="rounded-lg border bg-background focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/50">
      <div className="flex items-center justify-between gap-2 border-b bg-muted/30 px-2 py-1.5">
        <span className="font-mono text-muted-foreground text-xs">SQL · PostgreSQL</span>
        <div className="flex items-center gap-1.5">
          {action}
          <Button type="button" size="xs" onClick={() => run.current()}>
            <Play />
            Выполнить
          </Button>
        </div>
      </div>
      <div ref={host} className="h-52" />
    </div>
  );
}
