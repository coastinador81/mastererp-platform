/** Existing methods keep numeric references; new methods opt into text explicitly. */
export function manualMethod(configuration, method) {
  return configuration?.paymentDetails?.customMethods?.find(item => item.enabled && `custom:${item.id}` === method);
}
export function manualReferenceValid(method, reference) {
  return (method?.referenceFormat === 'text' ? /^[A-Za-z0-9][A-Za-z0-9 ._/-]{3,39}$/ : /^[0-9]{4,40}$/).test(reference);
}
export function manualFieldsValid(method, values = {}) {
  const definitions = method?.fields || [];
  if (Object.keys(values).some(key => !definitions.some(field => field.id === key))) return false;
  return definitions.every(field => {
    const value = values[field.id] || '';
    return typeof value === 'string' && value.length <= 120 && !/[\x00-\x1f]/.test(value)
      && (!field.required || Boolean(value.trim()))
      && (field.type !== 'tel' || !value.trim() || /^\+[1-9][0-9]{6,14}$/.test(value.trim()));
  });
}
