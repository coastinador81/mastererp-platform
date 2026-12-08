import { useState } from 'react';
import clsx from 'clsx';
import { estudioElementThumbUrl, type EstudioElement } from '../../api/estudioElements';
import { EstudioElementMark } from './EstudioElementMark';

/**
 * Portada de un elemento: la miniatura de su primera foto. Mientras llega, o si no se puede ver (sin fotos, Google
 * Cloud sin conectar, la cuenta no la tiene o falla la lectura), queda su inicial o el icono de su tipo, sin aviso.
 * Si la conexión de Google vuelve a estar lista (`cloudReturns` sube), la que falló se pide otra vez sola.
 * Es decorativa: el nombre va debajo.
 */
export function EstudioElementCover({ element, cloudReturns = 0 }: { element: EstudioElement; cloudReturns?: number }) {
  // Con el fallo se guarda en qué vuelta de la conexión ocurrió: en otra vuelta ya no cuenta.
  const [photo, setPhoto] = useState<{ status: 'waiting' | 'shown' | 'failed'; at: number }>({ status: 'waiting', at: cloudReturns });
  const status = element.photoCount <= 0 ? 'none' : photo.status === 'failed' && photo.at !== cloudReturns ? 'waiting' : photo.status;
  return (
    <span className={clsx('estudio-element-cover', element.type === 'character' && 'is-character')} aria-hidden="true">
      {status !== 'shown' ? <EstudioElementMark element={element} size={30} /> : null}
      {status === 'waiting' || status === 'shown' ? (
        <img src={estudioElementThumbUrl(element.id, 0)} alt="" loading="lazy" decoding="async" draggable={false}
          className={clsx(status === 'shown' && 'is-shown')} onLoad={() => setPhoto({ status: 'shown', at: cloudReturns })}
          onError={() => setPhoto({ status: 'failed', at: cloudReturns })} />
      ) : null}
    </span>
  );
}
