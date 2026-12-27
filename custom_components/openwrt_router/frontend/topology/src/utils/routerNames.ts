/**
 * Names of the routers by their Core id (`rtr_…`), from the topology snapshot.
 *
 * Most Enterprise routes only carry the id. The snapshot is loaded before any
 * tab opens, so a tab finds the names here; without one it shows the short id.
 */
let names: Readonly<Record<string, string>> = {};

export function setRouterNames(value: unknown): void {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return;
  names = Object.fromEntries(
    Object.entries(value).filter((e): e is [string, string] => typeof e[1] === 'string' && e[1].trim() !== ''),
  );
}

export function routerName(id: string): string | null {
  return Object.prototype.hasOwnProperty.call(names, id) ? names[id] : null;
}
