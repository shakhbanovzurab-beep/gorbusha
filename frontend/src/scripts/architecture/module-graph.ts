import { cyclesOf, reachableFrom } from "./graph";
import { resolveSpecifier } from "./locate";
import type { SourceFile } from "./source-files";

const EXTENSIONS = ["", ".ts", ".tsx", ".d.ts", ".css"];
/** Сборка грузит эти файлы сама: точка входа и объявления типов. */
const ENTRY = /^src\/main\.tsx$|\.d(\.json)?\.ts$|\.css$/;
/** Тесты, их помощники (`test-*.ts`), скрипты и инструменты сборки: корни, но не код продукта. */
const TOOLING = /\.test\.tsx?$|\/test-[\w-]+\.tsx?$|^src\/scripts\/|^tooling\/|^vite\.config\.ts$/;
/** Библиотека shadcn: компонент нужен не каждому продукту, но набор обновляется целиком. */
const VENDORED = /^src\/components\/(ui|calendar)\//;

/** Какие файлы проекта импортирует каждый файл; пакеты и ресурсы не входят. */
function moduleGraph(files: readonly SourceFile[]): Map<string, Set<string>> {
  const known = new Set(files.map((file) => file.path));
  const target = (from: string, specifier: string) => {
    const path = resolveSpecifier(from, specifier.replace(/\?.*$/, ""));
    return path === null ? undefined : EXTENSIONS.map((extension) => path + extension).find((name) => known.has(name));
  };
  return new Map(
    files.map((file) => [
      file.path,
      new Set(file.imports.map((specifier) => target(file.path, specifier)).filter((path) => path !== undefined)),
    ]),
  );
}

/** Циклы импортов между файлами и модули, до которых не доходит ни точка входа, ни инструменты сборки. */
export function findGraphProblems(files: readonly SourceFile[]): string[] {
  const graph = moduleGraph(files);
  const paths = [...graph.keys()];
  const product = reachableFrom(
    graph,
    paths.filter((path) => ENTRY.test(path) || (TOOLING.test(path) && !path.includes(".test."))),
  );
  const unused = paths.filter((path) => !product.has(path) && !TOOLING.test(path) && !VENDORED.test(path));
  return [
    ...cyclesOf(graph).map((group) => `import cycle: ${group.join(", ")}`),
    ...unused.map((path) => `${path}: is never loaded; nothing from src/main.tsx or the build reaches it`),
  ];
}
