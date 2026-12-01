/**
 * Nombre público de un autor para las cards.
 *
 * El seed de demo crea autores con nombre y apellido; si el usuario no los
 * tiene, se cae al username para no dejar la card vacía.
 */
export function authorDisplayName(
  user?: {
    username?: string | null;
    first_name?: string | null;
    last_name?: string | null;
  } | null
): string {
  const full = [user?.first_name, user?.last_name]
    .map((part) => (part || '').trim())
    .filter(Boolean)
    .join(' ');

  return full || (user?.username || '');
}

/** Etiqueta del rol del autor (`editor` → `Editor`). */
export function authorRoleLabel(user?: { role?: string | null } | null): string {
  const role = (user?.role || '').trim();

  if (!role) return '';

  return role.charAt(0).toUpperCase() + role.slice(1);
}
