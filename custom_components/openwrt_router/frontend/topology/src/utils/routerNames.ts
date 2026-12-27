/**
 * Names of the routers by their Core id (`rtr_…`), from the topology snapshot.
 *
 * Most Enterprise routes only carry the id. The snapshot is loaded before any
 * tab opens, so a tab finds the names here; without one it shows the short id.
 */
let names: Readonly<Record<string, string>> = {};
/** Core id by config entry id, from the same snapshot. */
let ids: Readonly<Record<string, string>> = {};

function texts(value: unknown): Record<string, string> | null {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return null;
  return Object.fromEntries(
    Object.entries(value).filter((e): e is [string, string] => typeof e[1] === 'string' && e[1].trim() !== ''),
  );
}

export function setRouterNames(value: unknown, entryIds?: unknown): void {
  names = texts(value) ?? names;
  ids = texts(entryIds) ?? ids;
}

/** The Core id of a router on the topology; null: unknown (older backend, Core not ready). */
export function routerIdOfEntry(entryId: string | null | undefined): string | null {
  return entryId && Object.prototype.hasOwnProperty.call(ids, entryId) ? ids[entryId] : null;
}

export function routerName(id: string): string | null {
  return Object.prototype.hasOwnProperty.call(names, id) ? names[id] : null;
}
