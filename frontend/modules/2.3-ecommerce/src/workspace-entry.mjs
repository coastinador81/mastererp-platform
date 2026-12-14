import { workspaceSections, workspaceHref, recordRoutes } from './navigation.mjs';

// Compatibility never transports OAuth parameters, tokens or tenant selection.
export function ecommerceWorkspacePath(hash = '') {
  const parts = String(hash).replace(/^#\/?/, '').split(/[?#]/, 1)[0].split('/');
  if (parts[0] === 'modulos' && parts[1] === 'catalogo') {
    const route = Object.keys(workspaceSections).find(key => workspaceSections[key] === 'catalogo/' + parts[2]);
    parts.splice(0, 3, route || 'summary');
  }
  const [route, rawId, action] = parts;
  if (!Object.hasOwn(workspaceSections, route)) return workspaceHref('summary');
  const base = workspaceHref(route);
  if (!rawId || parts.length > 3 || action && action !== 'view') return base;
  if (rawId === 'new' && parts.length === 2 && workspaceSections[route].startsWith('catalogo/')) {
    return base + '/nuevo/alta';
  }
  if (!recordRoutes.includes(route)) return base;
  try {
    const id = decodeURIComponent(rawId);
    return /^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$/.test(id) ? workspaceHref(route, id) : base;
  } catch { return base; }
}

export function ecommerceWorkspaceDestination(hash) {
  return 'https://ai-dev.uonify.com' + ecommerceWorkspacePath(hash);
}
