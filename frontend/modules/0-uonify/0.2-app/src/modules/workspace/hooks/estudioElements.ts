import { useCallback, useEffect, useRef, useState } from 'react';
import { USE_MOCKS } from '@/shared/api/config';
import { useSession } from '@/modules/auth';
import { httpEstudioElementsClient, type EstudioElement, type EstudioElementsClient } from '../api/estudioElements';

export interface EstudioElementsState {
  elements: EstudioElement[];
  /** Primera carga (o recarga) en curso. */
  loading: boolean;
  /** La última lectura falló: la lista enseñada puede no estar al día. */
  failed: boolean;
  reload: () => void;
}

/** Reintentos automáticos tras un fallo de lectura y su pausa base (crece en cada intento: 4 s, 8 s, 12 s…). */
export const AUTO_RETRIES = 5;
export const AUTO_RETRY_MS = 4000;

/**
 * Elementos del cliente para la pantalla del Estudio. Solo lee. Con datos simulados o sin sesión la lista queda
 * vacía, como la Biblioteca de vídeos. Cada lectura cancela la anterior.
 */
export function useEstudioElements(client: EstudioElementsClient = httpEstudioElementsClient): EstudioElementsState {
  const account = useSession().user?.email;
  const enabled = !USE_MOCKS && Boolean(account);
  const [round, setRound] = useState(0);
  // Resultado de la última lectura terminada, con la clave de la petición que lo trajo: mientras la clave actual no
  // coincide, hay una lectura en curso (sin estados que se pongan a mano dentro del efecto).
  const [result, setResult] = useState<{ key: string; elements: EstudioElement[]; failed: boolean } | null>(null);
  const key = `${account ?? ''}:${round}`;
  // Un fallo pasajero (p. ej. la API reiniciándose al publicar, 12-12-2026) se reintenta solo, con pausas crecientes,
  // sin que el cliente tenga que pulsar «Reintentar». Un acierto vuelve a dar los reintentos.
  const retries = useRef(0);

  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | null = null;
    client.list(controller.signal).then(
      list => {
        if (controller.signal.aborted) return;
        retries.current = 0;
        setResult({ key, elements: list, failed: false });
      },
      // Si falla, se conserva la lista anterior SOLO si era de esta misma cuenta (nunca la de otra sesión).
      () => {
        if (controller.signal.aborted) return;
        setResult(previous => ({ key, elements: previous?.key.startsWith(`${account}:`) ? previous.elements : [], failed: true }));
        if (retries.current < AUTO_RETRIES) {
          retries.current += 1;
          timer = setTimeout(() => setRound(value => value + 1), AUTO_RETRY_MS * retries.current);
        }
      },
    );
    return () => { controller.abort(); if (timer) clearTimeout(timer); };
  }, [account, client, enabled, key]);

  const reload = useCallback(() => setRound(value => value + 1), []);
  if (!enabled) return { elements: [], loading: false, failed: false, reload };
  // Al recargar se sigue viendo la lista anterior; nunca la de otra cuenta.
  const mine = result && result.key.startsWith(`${account}:`) ? result : null;
  return { elements: mine?.elements ?? [], loading: result?.key !== key, failed: mine?.failed ?? false, reload };
}
