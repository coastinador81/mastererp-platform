import { ApiError, api } from '@/shared/api/client';
import { apiUrl } from '@/shared/api/config';
import { ESTUDIO_UPLOAD_MAX_MB } from './estudioUploads';
import { forgetSharedRead, sharedRead, withSignal } from './sharedRead';

/**
 * Elementos del Estudio, paso 4.1 (orden del dueño del 05-12-2026; veredicto del Consultor del mismo día):
 * personajes, productos u objetos, lugares y estilos que el cliente guarda con 1 a 3 fotos suyas para usarlos en
 * cualquier pieza por su nombre.
 *
 *   GET  /api/uony/estudio/elements  → 200 {elements: [{id, type, name, photoCount}]}, solo los del dueño de sesión.
 *   POST /api/uony/estudio/elements  multipart: «type», «name» y de 1 a 3 partes «files» (JPG o PNG, 10 MB cada una)
 *                                     → 201 {element: {id, type, name, photoCount}}.
 *   GET  /api/uony/estudio/elements/{id}/photos/{pos}[?variant=thumb]  (pos de 0 a 2)
 *                                     → 200 con la foto (JPG o PNG), solo para el dueño de sesión; «thumb» = miniatura.
 *                                     Errores {error}: 404 element_not_found / photo_not_found, 403 pilot_only,
 *                                     409 cloud_not_ready, 503 photo_unavailable.
 *
 * Las fotos se guardan en el Google Cloud del propio cliente; no se llama a ningún modelo ni se cobra nada.
 * CARD-SAFE (D-PROTECCIÓN): la respuesta solo trae id opaco, tipo, nombre y número de fotos; el cliente copia SOLO
 * esos campos (nunca rutas, gs://, hashes ni URLs) y falla cerrado ante cualquier forma inesperada. Una foto es
 * una imagen opaca: su dirección solo lleva el id del elemento y la posición. Solo se lee; editar y borrar, no.
 * Persona real FUERA de 4.1: el backend guarda siempre is_real_person=false y sin voz.
 */

export type EstudioElementType = 'character' | 'product' | 'place' | 'style';
// 11-12-2026 (dueño): Estilo se retira; la luz, el ángulo y la cámara van en la indicación de cada plano. Los estilos
// antiguos se siguen leyendo sin romper la lista, pero no se enseñan ni se crean.
export const ESTUDIO_ELEMENT_TYPES: readonly EstudioElementType[] = ['character', 'product', 'place'];
const READABLE_TYPES: readonly EstudioElementType[] = [...ESTUDIO_ELEMENT_TYPES, 'style'];

/** Nombre con el que se cita el elemento en el chat (como en Flow): @ y el nombre sin espacios. */
export function estudioElementHandle(name: string): string {
  return `@${name.replace(/\s+/g, '').replace(/^@+/, '')}`;
}

export interface EstudioElement {
  /** uuid opaco del elemento. */
  id: string;
  type: EstudioElementType;
  name: string;
  photoCount: number;
  /** Voz de un personaje (paso 5): la que Uony usa al ponerle voz en off. Solo personajes. */
  voice?: EstudioVoice;
}

/** Voces de Google que puede llevar un personaje, con su descripción en llano. */
export const ESTUDIO_VOICES = {
  Kore: 'Voz de mujer, cálida',
  Aoede: 'Voz de mujer, enérgica',
  Charon: 'Voz de hombre, grave',
  Puck: 'Voz de hombre, cercana',
} as const;
export type EstudioVoice = keyof typeof ESTUDIO_VOICES;
const VOICE_IDS = Object.keys(ESTUDIO_VOICES) as EstudioVoice[];

export interface EstudioElementChange { name?: string; type?: EstudioElementType; voice?: EstudioVoice | null }

/** Rótulos en español: singular para la tarjeta y el diálogo, plural para las pestañas. */
export const ESTUDIO_ELEMENT_LABELS: Record<EstudioElementType, { one: string; many: string }> = {
  character: { one: 'Personaje', many: 'Personajes' },
  product: { one: 'Producto u objeto', many: 'Productos u objetos' },
  place: { one: 'Lugar', many: 'Lugares' },
  style: { one: 'Estilo', many: 'Estilos' },
};

export const ESTUDIO_ELEMENT_MIN_PHOTOS = 1;
export const ESTUDIO_ELEMENT_MAX_PHOTOS = 3;
export const ESTUDIO_ELEMENT_NAME_MAX = 120;
const PHOTO_TYPES = ['image/jpeg', 'image/png'];
const MAX_BYTES = ESTUDIO_UPLOAD_MAX_MB * 1024 * 1024;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const PATH = '/uony/estudio/elements';

/** «1 foto» / «3 fotos». */
export function estudioPhotoCount(count: number): string {
  return count === 1 ? '1 foto' : `${count} fotos`;
}

function bad(data: unknown): ApiError {
  return new ApiError(502, data, 'El Estudio devolvió una respuesta inesperada. Inténtalo de nuevo.');
}

/** Copia card-safe de un elemento; null si la forma no es la del contrato. */
export function estudioElementOf(value: unknown): EstudioElement | null {
  const v = value as Partial<EstudioElement> | null;
  if (!v || typeof v !== 'object') return null;
  if (typeof v.id !== 'string' || !UUID.test(v.id)) return null;
  if (!READABLE_TYPES.includes(v.type as EstudioElementType)) return null;
  if (typeof v.name !== 'string' || !v.name.trim() || v.name.length > ESTUDIO_ELEMENT_NAME_MAX) return null;
  if (!Number.isInteger(v.photoCount) || (v.photoCount as number) < 0) return null;
  const element: EstudioElement = { id: v.id, type: v.type as EstudioElementType, name: v.name, photoCount: v.photoCount as number };
  if (element.type === 'character' && VOICE_IDS.includes(v.voice as EstudioVoice)) element.voice = v.voice as EstudioVoice;
  return element;
}

const byName = (a: EstudioElement, b: EstudioElement) => a.name.localeCompare(b.name, 'es', { sensitivity: 'base' });

/** Lista de elementos del cliente, por nombre. Un solo elemento mal formado invalida la respuesta entera. */
export function listEstudioElements(signal?: AbortSignal): Promise<EstudioElement[]> {
  return withSignal(sharedRead(PATH, readEstudioElements), signal);
}

async function readEstudioElements(): Promise<EstudioElement[]> {
  const data = await api.get<{ elements?: unknown } | null>(PATH);
  if (!data || !Array.isArray(data.elements)) throw bad(data);
  const elements = data.elements.map(estudioElementOf);
  if (elements.some(element => element === null)) throw bad(data);
  return (elements as EstudioElement[]).filter(element => element.type !== 'style').sort(byName);
}

export interface EstudioElementDraft {
  type: EstudioElementType | null;
  name: string;
  files: File[];
}

/** Crea el elemento (multipart: type, name y files repetido). Falla cerrado si no vuelve un elemento válido. */
export async function createEstudioElement(draft: EstudioElementDraft, signal?: AbortSignal): Promise<EstudioElement> {
  if (!draft.type) throw new ApiError(422, { error: 'element_invalid' });
  const body = new FormData();
  body.append('type', draft.type);
  body.append('name', draft.name.trim());
  draft.files.forEach(file => body.append('files', file));
  forgetSharedRead(PATH);
  const data = await api.post<{ element?: unknown } | null>(PATH, body, { signal });
  const element = estudioElementOf(data?.element);
  if (!element) throw bad(data);
  return element;
}

const photoPath = (elementId: string, position: number) => `${PATH}/${elementId}/photos/${position}`;

/** Dirección de la miniatura de una foto, para un <img>: la sesión viaja en la cookie. */
export function estudioElementThumbUrl(elementId: string, position: number): string {
  return apiUrl(`${photoPath(elementId, position)}?variant=thumb`);
}

/**
 * Lee la foto completa de un elemento. Solo vale una imagen JPG o PNG con contenido: cualquier otra respuesta falla
 * cerrado. Si el servidor la niega, el error lleva su código ({error}), para decir por qué no se ve.
 */
export async function readEstudioElementPhoto(elementId: string, position: number, signal?: AbortSignal): Promise<Blob> {
  let photo: Blob;
  try {
    photo = await api.get<Blob>(photoPath(elementId, position), { responseType: 'blob', signal });
  } catch (error) {
    // Al pedir una imagen, el cuerpo de un rechazo llega también como binario: se recupera su {error, message}.
    const body = error instanceof ApiError ? error.data as Partial<Blob> | null : null;
    if (!(error instanceof ApiError) || typeof body?.text !== 'function') throw error;
    let data: unknown = null;
    try { data = JSON.parse(await body.text()); } catch { /* Sin cuerpo legible: vale el estado. */ }
    throw new ApiError(error.status, data);
  }
  const type = typeof photo?.type === 'string' ? photo.type.split(';')[0].trim().toLowerCase() : '';
  if (!PHOTO_TYPES.includes(type) || !photo.size) throw bad(null);
  return photo;
}

/** Por qué no se ve una foto: ya no está, falta conectar Google Cloud, la cuenta no la tiene o no se pudo leer. */
export type EstudioPhotoProblem = 'missing' | 'cloud' | 'pilot' | 'unavailable';

/** Motivo según el código del contrato y, si no viene, el estado. Lo desconocido se trata como un fallo pasajero. */
export function estudioPhotoProblemOf(error: unknown): EstudioPhotoProblem {
  const status = error instanceof ApiError ? error.status : 0;
  switch (estudioElementErrorCode(error)) {
    case 'element_not_found':
    case 'photo_not_found': return 'missing';
    case 'cloud_not_ready': return 'cloud';
    case 'pilot_only': return 'pilot';
    case null: return status === 404 ? 'missing' : status === 409 ? 'cloud' : status === 403 ? 'pilot' : 'unavailable';
    default: return 'unavailable';
  }
}

/** Puerto inyectable: la app usa las rutas reales; las pruebas, un doble con respuestas del contrato. */
export interface EstudioElementsClient {
  list(signal?: AbortSignal): Promise<EstudioElement[]>;
  create(draft: EstudioElementDraft, signal?: AbortSignal): Promise<EstudioElement>;
  photo(elementId: string, position: number, signal?: AbortSignal): Promise<Blob>;
  /** Renombra o cambia de tipo (boceto v3). Opcional: los dobles antiguos de las pruebas no lo traen. */
  update?(elementId: string, change: EstudioElementChange, signal?: AbortSignal): Promise<EstudioElement>;
  /** Borra el elemento; las piezas ya creadas no cambian. */
  remove?(elementId: string, signal?: AbortSignal): Promise<void>;
}

export async function updateEstudioElement(elementId: string, change: EstudioElementChange,
  signal?: AbortSignal): Promise<EstudioElement> {
  forgetSharedRead(PATH);
  const data = await api.patch<{ element?: unknown } | null>(`${PATH}/${encodeURIComponent(elementId)}`, change, { signal });
  const element = estudioElementOf(data?.element);
  if (!element) throw bad(data);
  return element;
}

export async function removeEstudioElement(elementId: string, signal?: AbortSignal): Promise<void> {
  forgetSharedRead(PATH);
  await api.delete(`${PATH}/${encodeURIComponent(elementId)}`, { signal });
}

export const httpEstudioElementsClient: EstudioElementsClient = {
  list: listEstudioElements, create: createEstudioElement, photo: readEstudioElementPhoto,
  update: updateEstudioElement, remove: removeEstudioElement,
};

/** Motivo en llano por el que una foto no vale (formato o tamaño), o null si vale. */
export function estudioPhotoProblem(file: File): string | null {
  if (!PHOTO_TYPES.includes(file.type)) return `«${file.name}» no es una foto JPG o PNG.`;
  if (file.size <= 0) return `«${file.name}» está vacía.`;
  if (file.size > MAX_BYTES) return `«${file.name}» pesa demasiado: el máximo es ${ESTUDIO_UPLOAD_MAX_MB} MB por foto.`;
  return null;
}

export interface EstudioElementDraftErrors { type?: string; name?: string; files?: string }

/** Validación en el cliente antes de enviar (el servidor vuelve a validarlo todo). */
export function validateEstudioElementDraft(draft: EstudioElementDraft): EstudioElementDraftErrors {
  const errors: EstudioElementDraftErrors = {};
  if (!draft.type || !ESTUDIO_ELEMENT_TYPES.includes(draft.type)) errors.type = 'Elige qué tipo de elemento es.';
  const name = draft.name.trim();
  if (!name) errors.name = 'Ponle un nombre: así lo reconocerá Uony.';
  else if (name.length > ESTUDIO_ELEMENT_NAME_MAX) errors.name = `El nombre puede tener como máximo ${ESTUDIO_ELEMENT_NAME_MAX} caracteres.`;
  if (draft.files.length < ESTUDIO_ELEMENT_MIN_PHOTOS) errors.files = 'Sube al menos una foto.';
  else if (draft.files.length > ESTUDIO_ELEMENT_MAX_PHOTOS) errors.files = `Como máximo ${ESTUDIO_ELEMENT_MAX_PHOTOS} fotos.`;
  else {
    const problem = draft.files.map(estudioPhotoProblem).find(Boolean);
    if (problem) errors.files = problem;
  }
  return errors;
}

/** Código card-safe del backend ({error}), o null. */
export function estudioElementErrorCode(error: unknown): string | null {
  if (error instanceof ApiError) {
    const data = error.data as { error?: unknown } | null;
    if (data && typeof data.error === 'string') return data.error;
  }
  return null;
}

/** Dónde se enseña el error del servidor en el diálogo: junto al campo o arriba, en general. */
export type EstudioElementErrorField = keyof EstudioElementDraftErrors | 'general';

/** Mensaje en llano para cada código del contrato (nunca se muestran datos internos). */
export function estudioElementServerError(error: unknown): { field: EstudioElementErrorField; message: string } {
  switch (estudioElementErrorCode(error)) {
    case 'element_name_taken': return { field: 'name', message: 'Ya tienes un elemento con ese nombre. Elige otro.' };
    case 'element_duplicate_photos': return { field: 'files', message: 'Hay dos fotos iguales. Quita una o cámbiala por otra.' };
    case 'upload_too_large':
    case 'body_too_large': return { field: 'files', message: `Alguna foto pesa demasiado: el máximo es ${ESTUDIO_UPLOAD_MAX_MB} MB por foto.` };
    case 'upload_rejected': return { field: 'files', message: 'Alguna foto no se ha podido leer. Prueba con otro JPG o PNG.' };
    case 'element_not_found': return { field: 'general', message: 'Ese elemento ya no existe. Cierra y vuelve a abrir Elementos.' };
    case 'element_invalid': return { field: 'general', message: 'Revisa el tipo, el nombre y las fotos (de 1 a 3) e inténtalo de nuevo.' };
    case 'cloud_not_ready': return { field: 'general', message: 'Para guardar tus fotos, conecta antes tu Google Cloud. Pídeselo a Uony aquí al lado.' };
    case 'pilot_only': return { field: 'general', message: 'Los elementos aún no están disponibles para tu cuenta.' };
    case 'upload_unavailable': return { field: 'general', message: 'Ahora mismo no se pueden guardar fotos. Inténtalo de nuevo en unos minutos.' };
    default:
      if (error instanceof TypeError) return { field: 'general', message: 'Sin conexión. Revisa tu red e inténtalo de nuevo.' };
      return { field: 'general', message: 'No se ha podido guardar el elemento. Inténtalo de nuevo.' };
  }
}
