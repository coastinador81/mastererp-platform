import crypto from 'node:crypto';
import fs from 'node:fs';

export const MANIFEST_VERSION = 1;

export function fileChecksum(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('base64');
}

export function manifestEntry(item) {
  return {
    checksum: item.checksum,
    bytes: item.bytes,
    contentType: item.type,
    cacheControl: item.cache,
  };
}

export function createManifest(plan, fingerprint) {
  return {
    version: MANIFEST_VERSION,
    fingerprint,
    entries: Object.fromEntries(plan.map((item) => [item.key, manifestEntry(item)])),
  };
}

export function parseManifest(value) {
  if (!value || value.version !== MANIFEST_VERSION || typeof value.entries !== 'object' || Array.isArray(value.entries)) return null;
  return value;
}

export function manifestMatches(item, manifest) {
  const deployed = manifest?.entries?.[item.key];
  const wanted = manifestEntry(item);
  return Boolean(deployed
    && deployed.checksum === wanted.checksum
    && deployed.bytes === wanted.bytes
    && deployed.contentType === wanted.contentType
    && deployed.cacheControl === wanted.cacheControl);
}
