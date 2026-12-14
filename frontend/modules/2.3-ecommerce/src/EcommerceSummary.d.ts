import type { ComponentProps, ComponentType } from 'react';
import type Orders from '../2.3.1-orders/src/Orders.jsx';

declare const View: ComponentType<{
  runtime: ComponentProps<typeof Orders>['runtime'] & { orderHref?: (id: string) => string };
  context: { modules: string[]; permissions: string[] };
  navigate: (route: string) => void;
  cache?: boolean | { maxAge: number; get: (key: string) => unknown; set: (key: string, value: unknown) => void };
}>;

export default View;
