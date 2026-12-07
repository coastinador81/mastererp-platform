export const tourStorageKey = ({tourKey, scope, version}) =>
  `mastererp.tour.${scope}.${tourKey}.v${version}`;

export function hasSeenTour(storage, options) {
  try { return storage.getItem(tourStorageKey(options)) === 'seen'; }
  catch { return true; }
}

export function markTourSeen(storage, options) {
  try { storage.setItem(tourStorageKey(options), 'seen'); }
  catch {}
}
