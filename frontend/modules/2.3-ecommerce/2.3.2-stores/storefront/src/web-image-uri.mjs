/** Resolve Metro web image exports without native-only Image APIs.
 * @param {unknown} source
 * @returns {string}
 */
export function webImageUri(source) {
  if (typeof source === 'string') return source;
  if (source && typeof source === 'object' && 'uri' in source && typeof source.uri === 'string') return source.uri;
  return '';
}
