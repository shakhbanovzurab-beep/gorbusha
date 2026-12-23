import type { SourceFile } from "./source-files";

const DECLARED =
  /^export\s+(?:declare\s+|abstract\s+|async\s+)*(?:const|let|function\*?|class|interface|type|enum)\s+([\w$]+)/gm;
const LISTED = /^export\s+(?:type\s+)?\{([^}]*)\}(?!\s*from)/gm;
const IMPORTED = /^import\s+(?:type\s+)?(?:[\w$]+\s*,\s*)?\{([^}]*)\}\s*from/gm;
const COMMENT = /\/\*[\s\S]*?\*\/|(?<![:"'`\\])\/\/[^\n]*/g;
const WORD = /[A-Za-z_$][\w$]*/g;

/** Имена из списка `{ a, type B, c as d }`: `local` — слева от `as`, иначе имя, под которым символ виден дальше. */
const namesIn = (list: string, side: "local" | "public") =>
  list
    .split(",")
    .map((item) => item.replace(/^\s*type\s+/, "").split(/\s+as\s+/))
    .map((pair) => (side === "local" ? pair[0] : pair.at(-1))?.trim() ?? "")
    .filter((name) => name !== "");

/** Символы, которые файл импортирует и тут же экспортирует: реэкспорт без слова `from`. */
export function forwardedImports(text: string): string[] {
  const imported = new Set([...text.matchAll(IMPORTED)].flatMap((match) => namesIn(match[1], "public")));
  const listed = [...text.matchAll(LISTED)].flatMap((match) => namesIn(match[1], "local"));
  return listed.filter((name) => imported.has(name));
}

/** Сколько раз каждое слово встречается в коде вне комментариев. */
export function wordCounts(files: readonly SourceFile[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const file of files)
    for (const [word] of file.text.replace(COMMENT, "").matchAll(WORD)) counts.set(word, (counts.get(word) ?? 0) + 1);
  return counts;
}

/**
 * Экспорты, чьё имя не встречается в коде больше нигде: ни в другом модуле, ни в тесте, ни в самом файле. Имя,
 * совпавшее с чужим словом, сюда не попадёт: проверка молчит, но никогда не ошибается в обратную сторону.
 */
export function deadExports(file: SourceFile, counts: ReadonlyMap<string, number>): string[] {
  const declared = new Set([...file.text.matchAll(DECLARED)].map((match) => match[1]));
  const listed = [...file.text.matchAll(LISTED)].flatMap((match) => namesIn(match[1], "public"));
  return [
    ...[...declared].filter((name) => counts.get(name) === 1),
    // Имя из списка `export { … }` уже встретилось второй раз — при объявлении.
    ...listed.filter((name) => (counts.get(name) ?? 0) <= 2 && !declared.has(name)),
  ];
}
