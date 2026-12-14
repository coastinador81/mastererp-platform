export const tourStorageKey = ({tourKey, scope, version}) =>
  `mastererp.tour.${scope}.${tourKey}.v${version}`;

export function hasSeenTour(host, options) {
  try { return host.localStorage.getItem(tourStorageKey(options)) === 'seen'; }
  catch { return true; }
}

export function markTourSeen(host, options) {
  try { host.localStorage.setItem(tourStorageKey(options), 'seen'); }
  catch {}
}
