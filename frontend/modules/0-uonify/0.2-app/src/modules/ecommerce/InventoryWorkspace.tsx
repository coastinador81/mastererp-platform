import Inventory from '../../../../../2.1-inventory/2.1.1-inventory/src/Inventory.jsx';
import { workspaceHref } from '../../../../../2.3-ecommerce/src/navigation.mjs';
import type { ComponentProps } from 'react';

export function InventoryWorkspace({ runtime, recordId }: {
  runtime: ComponentProps<typeof Inventory>['runtime']; recordId: string;
}) {
  return <Inventory runtime={runtime} productId={recordId}
    detailHref={(id: string) => workspaceHref('inventory', id)} backHref={workspaceHref('inventory')} />;
}
