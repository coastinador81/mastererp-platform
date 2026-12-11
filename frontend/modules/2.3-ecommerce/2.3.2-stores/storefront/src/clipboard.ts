/** Copy only on explicit user action; callers report success after completion. */
export async function copyText(value: string) {
  if (typeof navigator !== 'undefined' && navigator.clipboard) {
    await navigator.clipboard.writeText(value);
    return;
  }
  if (typeof document === 'undefined') throw new Error('Clipboard unavailable');
  const field = document.createElement('textarea');
  field.value = value; field.style.position = 'fixed'; field.style.opacity = '0';
  document.body.append(field);
  try { field.select(); if (!document.execCommand('copy')) throw new Error('Clipboard unavailable'); }
  finally { field.remove(); }
}
