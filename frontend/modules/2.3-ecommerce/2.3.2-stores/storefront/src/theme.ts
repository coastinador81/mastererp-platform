export const colors = {
  primary: '#003B71',
  primaryDark: '#002F5A',
  primarySoft: '#F7F8FA',
  accent: '#FFC928',
  ink: '#202124',
  text: '#202124',
  muted: '#6b7280',
  line: '#E5E7EB',
  canvas: '#F7F8FA',
  surface: '#FFFFFF',
  danger: '#D62828',
  success: '#003B71',
  offer: '#D62828',
  navy: '#003B71',
} as const;

export const radii = { sm: 8, md: 12, lg: 20, pill: 999 } as const;
export const spacing = { xs: 6, sm: 10, md: 16, lg: 24, xl: 32 } as const;

/** Columna móvil en web (mismo ancho que customer-app legacy). */
export const contentWidth = 440;

/** Altura del cuerpo de navegación; el área segura se añade una sola vez. */
export const bottomNavHeight = 76;

/** Compact navigation only for the TuMandaito DEV storefront (and its local preview). */
export const storefrontNavHeight = (domain: string) => domain === 'tienda-dev.uonify.com' ? 56 : bottomNavHeight;

/** Durations from Native Motion; reduced-motion callers bypass transitions. */
export const motion = { press: 120, control: 150, selection: 180, route: 180, product: 220, assistantOpen: 300, assistantClose: 220, account: 220, orderDetail: 240, tracking: 220, progress: 300, confirmation: 650 } as const;

/** Shared panel width: slimmer assistant and product panels in TuMandaito DEV. */
export const storefrontPanelWidth = (width: number, domain: string) => Math.max(0, Math.min(domain === "tienda-dev.uonify.com" ? 360 : 400, width - (domain === "tienda-dev.uonify.com" ? 32 : 20)));
