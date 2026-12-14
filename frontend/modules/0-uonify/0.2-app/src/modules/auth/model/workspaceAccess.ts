/** Routing only: APIs remain the authority for module and company permissions. */
export const isManualWorkspacePath = (pathname: string): boolean => pathname.replace(/\/+$/, '').startsWith('/espacio/');
