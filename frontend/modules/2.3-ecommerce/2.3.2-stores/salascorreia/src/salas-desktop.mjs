/** Desktop is an explicit Salas-only web presentation, never a global breakpoint. */
export const SALAS_DESKTOP_BREAKPOINT = 1024;
export function isSalasDesktop(platform, width, domain) {
  return platform === 'web' && Number.isFinite(width) && width >= SALAS_DESKTOP_BREAKPOINT
    && String(domain).toLowerCase().replace(/^www\./, '') === 'salascorreia.pt';
}
