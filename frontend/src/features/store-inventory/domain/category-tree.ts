export interface CategoryNode {
  id: string;
  name: string;
  parentId: string | null;
}

export interface CategoryTreeEntry<T extends CategoryNode = CategoryNode> {
  category: T;
  depth: number;
  hasChildren: boolean;
}

export interface CategoryOption {
  name: string;
  label: string;
  depth: number;
}

// Родитель категории, только если цепочка не ведёт в себя и не теряется; иначе — верхний уровень.
function parentIdsOf<T extends CategoryNode>(categories: readonly T[]): Map<string, string | null> {
  const byId = new Map(categories.map((category) => [category.id, category]));
  const parents = new Map<string, string | null>();
  for (const category of categories) {
    const seen = new Set([category.id]);
    let parent = category.parentId;
    let valid = true;
    while (parent !== null) {
      if (seen.has(parent) || !byId.has(parent)) {
        valid = false;
        break;
      }
      seen.add(parent);
      parent = byId.get(parent)?.parentId ?? null;
    }
    parents.set(category.id, valid ? category.parentId : null);
  }
  return parents;
}

function childrenOf<T extends CategoryNode>(
  categories: readonly T[],
  parents: Map<string, string | null>,
): Map<string | null, T[]> {
  const children = new Map<string | null, T[]>();
  for (const category of categories) {
    const parent = parents.get(category.id) ?? null;
    children.set(parent, [...(children.get(parent) ?? []), category]);
  }
  for (const list of children.values()) {
    list.sort((a, b) => a.name.localeCompare(b.name));
  }
  return children;
}

/** Категории деревом: родитель, затем вложенные, с глубиной и признаком подкатегорий. */
export function categoryTree<T extends CategoryNode>(categories: readonly T[]): CategoryTreeEntry<T>[] {
  const parents = parentIdsOf(categories);
  const children = childrenOf(categories, parents);
  const ordered: CategoryTreeEntry<T>[] = [];
  const seen = new Set<string>();
  const walk = (parent: string | null, depth: number) => {
    for (const category of children.get(parent) ?? []) {
      if (seen.has(category.id)) continue;
      seen.add(category.id);
      const nested = children.get(category.id) ?? [];
      ordered.push({ category, depth, hasChildren: nested.length > 0 });
      walk(category.id, depth + 1);
    }
  };
  walk(null, 0);
  return ordered;
}

/** Варианты для выпадающих списков: полный путь словами и глубина для отступа. */
export function categoryOptions<T extends CategoryNode>(categories: readonly T[]): CategoryOption[] {
  const byId = new Map(categories.map((category) => [category.id, category]));
  const parents = parentIdsOf(categories);
  return categoryTree(categories).map(({ category, depth }) => {
    const parts: string[] = [];
    const seen = new Set<string>();
    let current: T | undefined = category;
    while (current !== undefined && !seen.has(current.id)) {
      seen.add(current.id);
      parts.push(current.name);
      const parent: string | null = parents.get(current.id) ?? null;
      current = parent === null ? undefined : byId.get(parent);
    }
    return { name: category.name, label: parts.reverse().join(" / "), depth };
  });
}

/** Категория и все её вложенные категории: их нельзя вложить в неё саму и удалить поодиночке. */
export function subtreeIds<T extends CategoryNode>(categories: readonly T[], rootId: string): Set<string> {
  const parents = parentIdsOf(categories);
  const children = childrenOf(categories, parents);
  const found = new Set<string>([rootId]);
  const queue = [rootId];
  while (queue.length > 0) {
    const current = queue.pop();
    if (current === undefined) break;
    for (const child of children.get(current) ?? []) {
      if (found.has(child.id)) continue;
      found.add(child.id);
      queue.push(child.id);
    }
  }
  return found;
}

/** Можно ли перетащить категорию внутрь другой: не в себя и не в собственную подкатегорию. */
export function canNestCategory<T extends CategoryNode>(
  categories: readonly T[],
  draggedId: string,
  targetId: string | null,
): boolean {
  if (targetId === null) return true;
  if (targetId === draggedId) return false;
  return !subtreeIds(categories, draggedId).has(targetId) && categories.some((item) => item.id === targetId);
}
