import { useId, useLayoutEffect, useState } from 'react';
import { errorMessage } from '@/shared/api/client';
import { acceptUpdatedTerms } from '../flows/updatedTerms';
import { useAuthSession } from '../hooks/useSession';
import { AI_CLAUSE_TEXT, AI_CLAUSE_TITLE } from '../model/legal';
import { UPDATED_TERMS_ACCEPT, UPDATED_TERMS_LINE, UPDATED_TERMS_RELOAD, termsChange, updatedTerms, updatedTermsTitle } from '../model/updatedTerms';
import type { TermsChecks } from '../state/authUi';
import { TermsLabel } from './TermsLabel';
import '../styles/updated-terms.css';

interface Props {
  /** Rechazo del servidor, si lo hubo: dice qué documentos han cambiado. */
  refusal?: unknown;
  disabled?: boolean;
  /** El servidor ha registrado la aceptación. */
  onAccepted: () => void;
  /** Título de lo que se pide (condiciones actualizadas o datos de la cuenta): quien lo enmarca lo pone encima. */
  onTitle?: (title: string) => void;
}

/**
 * Condiciones actualizadas que se aceptan sin salir de donde está el cliente (p. ej., la tarjeta de Google):
 * una casilla por documento cambiado, con su enlace y una línea de qué cambió. Las casillas las marca siempre
 * el cliente; el botón no se activa hasta que están todas y solo se envía lo marcado.
 */
export function UpdatedTerms({ refusal, disabled = false, onAccepted, onTitle }: Props) {
  const { consents } = useAuthSession();
  // Lo que se pide se fija al abrir: no cambia bajo el cursor mientras el cliente lee y marca.
  const [request, setRequest] = useState(() => updatedTerms(refusal, consents));
  const [checked, setChecked] = useState<readonly string[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const id = useId();
  const title = updatedTermsTitle(request);
  // Antes de pintar: el título nunca se ve vacío ni con el de otro caso.
  useLayoutEffect(() => { onTitle?.(title); }, [title, onTitle]);
  if (request === 'reload') return <p role="status">{UPDATED_TERMS_RELOAD}</p>;
  // No hay documentos por aceptar: lo que falta lo dice el servidor.
  if (request === 'profile') return <p role="status">{errorMessage(refusal)}</p>;
  const ids = request as (keyof TermsChecks)[];
  const complete = ids.every(item => checked.includes(item));
  const off = disabled || saving;
  const accept = async () => {
    if (off || !complete) return;
    setSaving(true); setError('');
    try {
      await acceptUpdatedTerms(ids);
      onAccepted();
    } catch (failure) {
      // El servidor pide algún documento más: se añade su casilla, sin marcar.
      if (Array.isArray((failure as { data?: { outdated?: unknown } } | null)?.data?.outdated)) setRequest(updatedTerms(failure, consents));
      setError(errorMessage(failure));
    } finally { setSaving(false); }
  };
  return <div className="uon-updated-terms">
    <p role="status">{UPDATED_TERMS_LINE}</p>
    <div className="uon-terms-list">
      {ids.map(item => {
        const change = termsChange(item);
        const clause = item === 'ai-third-party';
        return <div key={item} className="uon-updated-terms-item">
          {change && <p id={`${id}-${item}-change`} className="uon-updated-terms-change">{change}</p>}
          {clause && <div className="uon-terms-clause" id={`${id}-clause`}><strong>{AI_CLAUSE_TITLE}</strong> {AI_CLAUSE_TEXT}</div>}
          <div className="uon-terms-check">
            <input id={`${id}-${item}`} type="checkbox" name={item} checked={checked.includes(item)} disabled={off}
              aria-describedby={[change ? `${id}-${item}-change` : '', clause ? `${id}-clause` : ''].filter(Boolean).join(' ') || undefined}
              onChange={event => setChecked(event.target.checked ? [...checked, item] : checked.filter(other => other !== item))} />
            <label htmlFor={`${id}-${item}`}><TermsLabel id={item} /></label>
          </div>
        </div>;
      })}
    </div>
    {error && <p className="uon-updated-terms-error" role="alert">{error}</p>}
    <div className="uon-updated-terms-actions">
      <button type="button" className="uon-profile-submit" disabled={off || !complete} onClick={() => void accept()}>{UPDATED_TERMS_ACCEPT}</button>
    </div>
  </div>;
}
