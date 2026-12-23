/** Граф зависимостей: ключ — узел (файл или слайс), значение — на кого он ссылается. */
export type Graph = ReadonlyMap<string, ReadonlySet<string>>;

/** Циклы графа: каждая группа узлов, взаимно достижимых друг из друга (алгоритм Тарьяна). */
export function cyclesOf(graph: Graph): string[][] {
  const order = new Map<string, number>();
  const low = new Map<string, number>();
  const stack: string[] = [];
  const onStack = new Set<string>();
  const cycles: string[][] = [];
  const visit = (node: string): number => {
    const index = order.size;
    order.set(node, index);
    stack.push(node);
    onStack.add(node);
    let lowest = index;
    for (const next of graph.get(node) ?? []) {
      if (!order.has(next)) lowest = Math.min(lowest, visit(next));
      else if (onStack.has(next)) lowest = Math.min(lowest, low.get(next) ?? order.get(next) ?? index);
      low.set(node, lowest);
    }
    low.set(node, lowest);
    if (lowest === index) {
      const group = stack.splice(stack.indexOf(node));
      for (const member of group) onStack.delete(member);
      if (group.length > 1) cycles.push(group.toSorted());
    }
    return lowest;
  };
  for (const node of graph.keys()) if (!order.has(node)) visit(node);
  return cycles;
}

/** Всё, до чего можно дойти от корней. */
export function reachableFrom(graph: Graph, roots: Iterable<string>): Set<string> {
  const seen = new Set(roots);
  for (const node of seen) for (const next of graph.get(node) ?? []) seen.add(next);
  return seen;
}
