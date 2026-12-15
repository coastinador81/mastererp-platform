import type { ComponentType } from 'react';
import type { CustomPaymentMethod } from '../storefront/src/types';

type EditableFields = Pick<CustomPaymentMethod, 'name' | 'instructions' | 'referenceFormat' | 'fields'>;

declare const ManualPaymentEditor: ComponentType<{
  item: CustomPaymentMethod;
  onChange: (patch: Partial<EditableFields>) => void;
}>;

export default ManualPaymentEditor;
