import { useState } from 'react';
import clsx from 'clsx';
import { estudioElementThumbUrl, type EstudioElement } from '../../api/estudioElements';
import { EstudioElementMark } from './EstudioElementMark';

/**
 * Portada de un elemento: la miniatura de su primera foto. Mientras llega, o si no se puede ver (sin fotos, Google
 * Cloud sin conectar, la cuenta no la tiene o falla la lectura), queda su inicial o el icono de su tipo, sin aviso.
 * Es decorativa: el nombre va debajo.
 */
export function EstudioElementCover({ element }: { element: EstudioElement }) {
  const [photo, setPhoto] = useState<'waiting' | 'shown' | 'none'>(element.photoCount > 0 ? 'waiting' : 'none');
  return (
    <span className={clsx('estudio-element-cover', element.type === 'character' && 'is-character')} aria-hidden="true">
      {photo !== 'shown' ? <EstudioElementMark element={element} size={30} /> : null}
      {photo !== 'none' ? (
        <img src={estudioElementThumbUrl(element.id, 0)} alt="" loading="lazy" decoding="async" draggable={false}
          className={clsx(photo === 'shown' && 'is-shown')} onLoad={() => setPhoto('shown')} onError={() => setPhoto('none')} />
      ) : null}
    </span>
  );
}
