import { useEffect, useState } from 'react';
import { ChevronLeft, Folder } from 'lucide-react';
import { api, errorMessage } from '@/shared/api/client';
import { driveApi, type DriveFile } from '@/modules/drive';
import { listProducts, type CatalogProduct } from '@/modules/catalog';
import { fetchImageBlob } from '@/modules/pim-imagenes';

/**
 * Fuentes de fotos del diálogo «Nuevo elemento» (boceto v3, paso 5, 15-12-2026): además de subirlas del equipo, el
 * cliente las elige de su Google Drive o de la ficha de uno de sus productos. Cada foto elegida se baja al navegador
 * y entra en el mismo envío que una subida: el servidor la valida igual. Solo lee; no cobra nada.
 */

const IMAGE_MIMES = ['image/jpeg', 'image/png', 'image/webp'];
const FOLDER = 'application/vnd.google-apps.folder';

function asFile(blob: Blob, name: string): File {
  const type = IMAGE_MIMES.includes(blob.type) ? blob.type : 'image/jpeg';
  const ext = type === 'image/png' ? 'png' : type === 'image/webp' ? 'webp' : 'jpg';
  const base = name.replace(/\.[a-z0-9]{2,5}$/i, '').replace(/[^\p{L}\p{N} _-]/gu, '').trim().slice(0, 60) || 'foto';
  return new File([blob], `${base}.${ext}`, { type });
}

/** Navegador de Drive: carpetas y fotos; al pulsar una foto se baja y se añade. */
export function EstudioDrivePhotos({ room, onPick }: { room: number; onPick: (files: File[]) => void }) {
  const [trail, setTrail] = useState<Array<{ id: string; name: string }>>([{ id: 'root', name: 'Mi unidad' }]);
  // Resultado de la última lectura con la carpeta que lo trajo: mientras no coincide, se está abriendo.
  const [result, setResult] = useState<{ parent: string; files?: DriveFile[]; error?: string } | null>(null);
  const [pickError, setPickError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const parent = trail[trail.length - 1];
  const current = result?.parent === parent.id ? result : null;
  const files = current?.files ?? null;
  const error = pickError ?? current?.error ?? null;

  useEffect(() => {
    let alive = true;
    driveApi.files(parent.id, '')
      .then(page => { if (alive) setResult({ parent: parent.id, files: page.files.filter(file => file.mimeType === FOLDER || IMAGE_MIMES.includes(file.mimeType)) }); })
      .catch(failure => { if (alive) setResult({ parent: parent.id, error: errorMessage(failure, 'No podemos abrir tu Drive ahora. Comprueba la conexión en Nexus.') }); });
    return () => { alive = false; };
  }, [parent.id]);

  const pick = async (file: DriveFile) => {
    if (busy || room <= 0) return;
    setBusy(file.id);
    setPickError(null);
    try {
      await driveApi.select(file.id); // la descarga solo sirve archivos elegidos por el cliente
      const blob = await api.get<Blob>(`/connections/google-drive/materials/${encodeURIComponent(file.id)}/content`, { responseType: 'blob' });
      onPick([asFile(blob, file.name)]);
    } catch (failure) {
      setPickError(errorMessage(failure, 'No se ha podido traer esa foto de Drive.'));
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="estudio-photo-source" aria-label="Fotos de tu Google Drive">
      <div className="estudio-photo-source-head">
        {trail.length > 1 ? (
          <button type="button" className="estudio-text-button" onClick={() => { setPickError(null); setTrail(list => list.slice(0, -1)); }}>
            <ChevronLeft size={14} aria-hidden="true" /> Volver
          </button>
        ) : null}
        <strong>{parent.name}</strong>
      </div>
      {error ? <p role="alert" className="estudio-element-error">{error}</p>
        : files === null ? <p role="status" className="estudio-element-hint">Abriendo tu Drive…</p>
          : files.length === 0 ? <p className="estudio-element-hint">Aquí no hay fotos JPG, PNG ni WebP.</p> : (
            <ul className="estudio-photo-source-list">
              {files.map(file => (
                <li key={file.id}>
                  {file.mimeType === FOLDER ? (
                    <button type="button" onClick={() => { setPickError(null); setTrail(list => [...list, { id: file.id, name: file.name }]); }}>
                      <Folder size={15} aria-hidden="true" /> {file.name}
                    </button>
                  ) : (
                    <button type="button" disabled={!!busy || room <= 0} onClick={() => void pick(file)}>
                      {busy === file.id ? 'Añadiendo…' : file.name}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
    </section>
  );
}

/** Las URLs de las fotos guardadas en la ficha de un producto (images[] de textos u objetos, o image). */
export function productPhotoUrls(product: CatalogProduct): string[] {
  const raw = Array.isArray(product.images) ? product.images : [];
  const urls = raw.map(item => (typeof item === 'string' ? item
    : item && typeof item === 'object' ? (item as { url?: unknown; link?: unknown }).url ?? (item as { link?: unknown }).link : undefined))
    .filter((url): url is string => typeof url === 'string' && url.length > 0);
  if (typeof product.image === 'string' && product.image) urls.unshift(product.image);
  return [...new Set(urls)].slice(0, 24);
}

/** Productos del catálogo del cliente con fotos; al pulsar una foto se baja y se añade. */
export function EstudioProductPhotos({ room, onPick }: { room: number; onPick: (files: File[]) => void }) {
  const [products, setProducts] = useState<CatalogProduct[] | null>(null);
  const [chosen, setChosen] = useState<CatalogProduct | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    listProducts()
      .then(list => { if (alive) setProducts(list.filter(product => productPhotoUrls(product).length > 0)); })
      .catch(failure => { if (alive) setError(errorMessage(failure, 'No podemos leer tus productos ahora.')); });
    return () => { alive = false; };
  }, []);

  const pick = async (url: string, index: number) => {
    if (busy || room <= 0 || !chosen) return;
    setBusy(url);
    setError(null);
    try {
      onPick([asFile(await fetchImageBlob(url), `${chosen.name} ${index + 1}`)]);
    } catch {
      setError('No se ha podido traer esa foto de la ficha.');
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="estudio-photo-source" aria-label="Fotos de la ficha de un producto">
      {error ? <p role="alert" className="estudio-element-error">{error}</p> : null}
      {chosen ? (
        <>
          <div className="estudio-photo-source-head">
            <button type="button" className="estudio-text-button" onClick={() => setChosen(null)}>
              <ChevronLeft size={14} aria-hidden="true" /> Productos
            </button>
            <strong>{chosen.name}</strong>
          </div>
          <ul className="estudio-photo-source-grid">
            {productPhotoUrls(chosen).map((url, index) => (
              <li key={url}>
                <button type="button" disabled={!!busy || room <= 0} aria-label={`Añadir la foto ${index + 1} de ${chosen.name}`}
                  onClick={() => void pick(url, index)}>
                  <img src={url} alt="" loading="lazy" />
                  {busy === url ? <span>Añadiendo…</span> : null}
                </button>
              </li>
            ))}
          </ul>
        </>
      ) : products === null ? (error ? null : <p role="status" className="estudio-element-hint">Buscando tus productos…</p>)
        : products.length === 0 ? <p className="estudio-element-hint">Ninguno de tus productos tiene fotos en su ficha todavía.</p> : (
          <ul className="estudio-photo-source-list">
            {products.map(product => (
              <li key={product.sku}>
                <button type="button" onClick={() => setChosen(product)}>
                  {product.name} <small>· {productPhotoUrls(product).length} fotos</small>
                </button>
              </li>
            ))}
          </ul>
        )}
    </section>
  );
}
