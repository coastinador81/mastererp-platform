import type { ReactNode } from 'react';

export function ProductModel({ fallback }: { uri?: string; name: string; fallback: ReactNode }) {
  return <>{fallback}</>;
}
