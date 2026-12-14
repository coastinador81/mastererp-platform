import { uploadEstudioImage } from '../api/estudioUploads';

/** Solo fotos (como en Flow): el resto de archivos aún no se puede enviar a Uony. */
export function onlyPhotos(files: File[]): boolean {
  return files.length > 0 && files.every(file => /^image\/(png|jpe?g|webp)$/i.test(file.type));
}

/** El texto que acompaña a las fotos, para que Uony sepa que las tiene (las ve numeradas con su herramienta). */
export function photosNote(text: string, count: number): string {
  const note = count === 1 ? 'Te he adjuntado 1 foto de mi producto.' : `Te he adjuntado ${count} fotos de mi producto.`;
  return text ? `${text}\n\n(${note})` : note;
}

/**
 * Sube las fotos adjuntas al Estudio (inputs propios y verificados del cliente) antes de enviar el mensaje. Una
 * a una, en orden, para que la numeración de Uony siga el orden en que el cliente las eligió. Falla cerrado: si
 * una no sube, no se envía nada y el cliente lo ve.
 */
export async function uploadComposerPhotos(threadId: string, files: File[]): Promise<string[]> {
  const ids: string[] = [];
  // El id de cada foto viaja con el mensaje (photoIds) para que Uony la VEA (12-12), aunque ya estuviera subida.
  for (const file of files) ids.push((await uploadEstudioImage(threadId, file)).assetId);
  return ids;
}
