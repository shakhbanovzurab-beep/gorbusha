import { deadExports, forwardedImports, wordCounts } from "./exports";
import { cyclesOf } from "./graph";
import { checkImport } from "./import-rules";
import { locate } from "./locate";
import { findGraphProblems } from "./module-graph";
import { isGenerated, readSources } from "./source-files";
import { resolve } from "node:path";

const ROOT = resolve(import.meta.dirname, "../../..");
const MAX_LINES = 200;
const REEXPORT = /^\s*export\s+(type\s+)?(\*|\{[^}]*\})\s+from\s/m;
// Контекстное меню открывается и долгим нажатием пальца, поэтому его триггер берётся из общей обёртки.
const BARE_MENU_TRIGGER = /import\s*\{[^}]*\bContextMenuTrigger\b[^}]*\}\s*from\s*"@\/components\/ui\/context-menu"/;
const MENU_TRIGGER = "src/components/context-menu-trigger.tsx";
/** Библиотека shadcn и сгенерированный код экспортируют свой набор целиком, а не то, что нужно кабинету. */
const WHOLE_SURFACE = /^src\/components\/(ui|calendar)\/|\/generated\/|\.d\.ts$/;

/**
 * Все нарушения структуры кабинета (docs/architecture.md) строками «файл: сообщение»: лимит 200 строк,
 * никаких barrel-файлов и реэкспортов (F2-D4), слои слайсов и их импорты, никаких циклов между слайсами и
 * файлами, никакого кода, который никто не использует.
 */
export function findArchitectureProblems(): string[] {
  const problems: string[] = [];
  const edges = new Map<string, Set<string>>();
  const files = readSources(ROOT, "src", "tooling", "vite.config.ts");
  const counts = wordCounts(files);
  for (const file of files) {
    const report = (message: string) => problems.push(`${file.path}: ${message}`);
    if (file.lines > MAX_LINES && !isGenerated(file)) report(`${file.lines} lines, over the ${MAX_LINES}-line limit`);
    if (!file.path.endsWith(".css") && !WHOLE_SURFACE.test(file.path))
      for (const name of deadExports(file, counts)) report(`exports ${name}, which nothing uses`);
    if (file.path.endsWith(".css") || !file.path.startsWith("src/")) continue;
    if (/\/index\.(ts|tsx)$/.test(file.path)) report("is an index module; import the defining module instead (F2-D4)");
    if (REEXPORT.test(file.text) || (!WHOLE_SURFACE.test(file.path) && forwardedImports(file.text).length > 0))
      report("re-exports another module; import the defining module instead (F2-D4)");
    if (file.path !== MENU_TRIGGER && BARE_MENU_TRIGGER.test(file.text))
      report(`imports the bare ContextMenuTrigger; use ${MENU_TRIGGER} so a long press opens the menu on touch`);
    const from = locate(file.path);
    if (from.kind === "scripts") continue;
    for (const specifier of file.imports)
      checkImport(file.path, specifier, report, (to) => {
        if (from.kind !== "feature") return;
        edges.set(from.slice, (edges.get(from.slice) ?? new Set()).add(to));
      });
  }
  // Слайсы зависят друг от друга только в одну сторону.
  for (const group of cyclesOf(edges)) problems.push(`slice cycle: ${group.join(", ")}`);
  return [...new Set([...problems, ...findGraphProblems(files)])];
}
