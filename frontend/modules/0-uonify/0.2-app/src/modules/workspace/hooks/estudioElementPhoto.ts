import { useCallback, useEffect, useState } from 'react';
import { estudioPhotoProblemOf, type EstudioElementsClient, type EstudioPhotoProblem } from '../api/estudioElements';

export type EstudioElementPhotoState =
  | { status: 'loading' }
  /** Dirección local de la foto ya leída; deja de valer al cerrar o al cambiar de foto. */
  | { status: 'ready'; url: string }
  | { status: EstudioPhotoProblem };

/**
 * Foto completa de un elemento, para verla al abrirlo. Solo lee. Cada cambio de foto cancela la lectura anterior y
 * libera su imagen; al cerrar no queda nada en memoria. Con `position` en null no se pide nada. Si la foto no se veía
 * por Google Cloud y la conexión vuelve a estar lista (`cloudReturns` sube), se pide otra vez sola.
 */
export function useEstudioElementPhoto(client: EstudioElementsClient, elementId: string, position: number | null, cloudReturns = 0):
  EstudioElementPhotoState & { retry: () => void } {
  const [round, setRound] = useState(0);
  const [returns, setReturns] = useState(cloudReturns);
  // Resultado de la última lectura terminada, con la clave de la petición que lo trajo: mientras no coincide con la
  // actual, hay una lectura en curso.
  const [result, setResult] = useState<{ key: string; state: EstudioElementPhotoState } | null>(null);
  const key = `${elementId}:${position}:${round}`;

  useEffect(() => {
    if (position === null) return undefined;
    const controller = new AbortController();
    let url: string | null = null;
    client.photo(elementId, position, controller.signal).then(
      photo => {
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(photo);
        setResult({ key, state: { status: 'ready', url } });
      },
      error => { if (!controller.signal.aborted) setResult({ key, state: { status: estudioPhotoProblemOf(error) } }); },
    );
    return () => {
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [client, elementId, position, key]);

  const retry = useCallback(() => setRound(value => value + 1), []);
  let state: EstudioElementPhotoState = result?.key === key ? result.state : { status: 'loading' };
  if (returns !== cloudReturns) {
    setReturns(cloudReturns);
    if (state.status === 'cloud') { setRound(value => value + 1); state = { status: 'loading' }; }
  }
  return { ...state, retry };
}
