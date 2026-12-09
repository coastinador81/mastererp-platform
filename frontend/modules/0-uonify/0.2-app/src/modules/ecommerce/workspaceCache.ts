import { currentAccountEmail } from '@/modules/auth';
import { queryClient } from '@/shared/api/queryClient';

const MAX_READS = 120;
const FRESH_MS = 30 * 60_000;
type Read = { value: unknown; expires: number };

export function createEcommerceCache() {
  const reads = new Map<string, Read>();
  const summary = new Map<string, unknown>();
  const pending = new Map<string, Promise<unknown>>();
  let generation = 0;

  return {
    summary: {
      maxAge: FRESH_MS,
      get(key: string) { return key === 'generation' ? generation : summary.get(key); },
      set(key: string, value: unknown) { summary.set(key, value); },
    },
    invalidate() {
      generation++;
      reads.clear();
      summary.clear();
      pending.clear();
    },
    async read(url: string, options: RequestInit, fetch: () => Promise<unknown>) {
      options.signal?.throwIfAborted();
      const saved = reads.get(url);
      if (saved && saved.expires > Date.now()) return structuredClone(saved.value);
      reads.delete(url);

      const current = generation;
      let work = options.signal ? undefined : pending.get(url);
      if (!work) {
        work = fetch().then(value => {
          if (current === generation && !options.signal?.aborted) {
            if (reads.size >= MAX_READS && !reads.has(url)) {
              const oldest = reads.keys().next().value;
              if (oldest !== undefined) reads.delete(oldest);
            }
            reads.set(url, { value: structuredClone(value), expires: Date.now() + FRESH_MS });
          }
          return value;
        });
        if (!options.signal) {
          const shared = work;
          pending.set(url, shared);
          const clear = () => { if (pending.get(url) === shared) pending.delete(url); };
          void shared.then(clear, clear);
        }
      }
      const value = await work;
      options.signal?.throwIfAborted();
      return structuredClone(value);
    },
  };
}

let active: { account: string; scope: string; cache: ReturnType<typeof createEcommerceCache> } | undefined;

queryClient.getQueryCache().subscribe(() => {
  if (active && active.account !== currentAccountEmail()) {
    active.cache.invalidate();
    active = undefined;
  }
});

export function workspaceCache(account: string | null, scope: string) {
  if (active && (active.account !== account || active.scope !== scope)) {
    active.cache.invalidate();
    active = undefined;
  }
  if (!account) return createEcommerceCache();
  if (!active) active = { account, scope, cache: createEcommerceCache() };
  return active.cache;
}
