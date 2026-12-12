import { api } from '@/shared/api/client';

/**
 * Documentos del «+» del chat (11-12-2026, dueño: «PDF, Excel, imágenes, etc.»). Se guardan en la carpeta
 * Uonify del Drive del cliente (la misma subida que Nexus › Drive) y Uony los lee desde ahí, dentro del alcance
 * que fija el servidor. Las fotos siguen su camino propio: el Estudio (composerPhotos).
 */
const DOCUMENT_TYPES: Record<string, string> = {
  pdf: 'application/pdf',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  csv: 'text/csv',
  txt: 'text/plain',
};
export const DOCUMENT_ACCEPT = '.pdf,.xlsx,.docx,.csv,.txt';
export const PHOTO_ACCEPT = 'image/png,image/jpeg,image/webp';

export function isPhoto(file: File): boolean {
  return /^image\/(png|jpe?g|webp)$/i.test(file.type);
}

/** El tipo por la extensión: Windows llama «application/vnd.ms-excel» a un CSV y Drive solo admite los suyos. */
export function documentType(file: File): string | null {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? '';
  return DOCUMENT_TYPES[extension] ?? null;
}

/** Sube los documentos en orden; falla cerrado (si uno no sube, no se envía el mensaje). */
export async function uploadComposerDocuments(files: File[]): Promise<string[]> {
  const names: string[] = [];
  for (const file of files) {
    const type = documentType(file);
    if (!type) throw new Error(`${file.name}: usa PDF, Excel (.xlsx), Word (.docx), CSV o texto.`);
    await api.post('/connections/google-drive/upload', file, {
      params: { name: file.name, requestId: crypto.randomUUID() },
      headers: { 'Content-Type': type }, signal: AbortSignal.timeout(90_000),
    });
    names.push(file.name);
  }
  return names;
}

/** Lo que Uony recibe con el mensaje: qué se adjuntó y dónde está, para que lo lea por su nombre. */
export function attachmentsNote(text: string, photos: number, documents: string[]): string {
  const parts: string[] = [];
  if (photos) parts.push(photos === 1 ? 'Te he adjuntado 1 foto de mi producto.' : `Te he adjuntado ${photos} fotos de mi producto.`);
  if (documents.length) {
    const list = documents.map(name => `«${name}»`).join(', ');
    parts.push(`${documents.length === 1 ? 'Te he adjuntado el archivo' : 'Te he adjuntado los archivos'} ${list}, `
      + 'guardado' + (documents.length === 1 ? '' : 's') + ' en mi carpeta Uonify de Google Drive. Léelo'
      + (documents.length === 1 ? '' : 's') + ' para responderme.');
  }
  const note = parts.join(' ');
  return text ? `${text}\n\n(${note})` : note;
}
