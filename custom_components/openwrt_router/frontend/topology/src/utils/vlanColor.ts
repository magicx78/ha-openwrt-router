/**
 * Shared VLAN color palette.
 *
 * Returns a deterministic colour (a CSS variable of the IoT OWL theme,
 * brand/owl-theme.css) for a given VLAN id, so the same VLAN
 * always renders in the same color across the panel (port chips, VLAN
 * badges, edge labels, wiring view).
 */

export const VLAN_COLORS = [
  'var(--vlan-c0)', 'var(--vlan-c1)', 'var(--vlan-c2)', 'var(--vlan-c3)',
  'var(--vlan-c4)', 'var(--vlan-c5)', 'var(--vlan-c6)',
] as const;

export function vlanColor(vlanId: number): string {
  return VLAN_COLORS[vlanId % VLAN_COLORS.length];
}
