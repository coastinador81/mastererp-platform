import type { ComponentProps, ComponentType } from 'react';
import type Orders from '../../../2.3-ecommerce/2.3.1-orders/src/Orders.jsx';

declare const Inventory: ComponentType<{
  runtime: ComponentProps<typeof Orders>['runtime'] & { invalidateReads?: () => void };
  productId?: string | null;
  detailHref?: (id: string) => string;
  backHref?: string;
}>;
export default Inventory;
