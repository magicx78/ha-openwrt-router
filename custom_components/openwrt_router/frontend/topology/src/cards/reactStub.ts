/**
 * Stands in for "react" in the card bundle (vite.cards.config.ts). The cards
 * use only the pure part of useAlerts.ts; its hook is never called there.
 */
export function useMemo<T>(make: () => T): T {
  return make();
}
