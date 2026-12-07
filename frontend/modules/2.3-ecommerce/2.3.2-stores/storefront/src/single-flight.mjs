const pending = new Map();

export function singleFlight(key, request) {
  const current = pending.get(key);
  if (current) return current;
  const promise = Promise.resolve().then(request);
  pending.set(key, promise);
  promise.finally(() => {
    if (pending.get(key) === promise) pending.delete(key);
  }).catch(() => {});
  return promise;
}
