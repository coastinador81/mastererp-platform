import { useEffect, useId, useRef, useState } from 'react';
import { ChevronDown, SlidersHorizontal } from 'lucide-react';
import {
  DEFAULT_NEXT_PIECE, getEstudioNextPiece, nextPieceLabel, saveEstudioNextPiece, totalEur, type EstudioNextPiece,
} from '../../api/estudioNextPiece';
import '../../styles/estudio-next-piece.css';

const KINDS: { id: EstudioNextPiece['kind']; label: string }[] = [{ id: 'image', label: 'Imagen' }, { id: 'video', label: 'Vídeo' }];
const ASPECTS: { id: EstudioNextPiece['aspect']; label: string }[] = [{ id: '16:9', label: '16:9' }, { id: '9:16', label: '9:16' }];
// Calidad, nunca un modelo: Uonify elige el de cada calidad (decisión del dueño).
const QUALITIES: { id: EstudioNextPiece['quality']; label: string; detail: string }[] = [
  { id: 'alta', label: 'Alta', detail: 'La mejor' },
  { id: 'media', label: 'Media', detail: 'Equilibrada' },
  { id: 'baja', label: 'Baja', detail: 'Rápida y económica' },
];
// Versiones de la misma pieza, como en el boceto: cada una es una pieza propia y se paga aparte.
const COUNTS: { id: 1 | 2 | 3 | 4; label: string }[] = [1, 2, 3, 4].map(n => ({ id: n as 1 | 2 | 3 | 4, label: `x${n}` }));

function Choice<T extends string | number>({ label, options, value, onChange }: {
  label: string; options: { id: T; label: string; detail?: string }[]; value: T; onChange: (value: T) => void;
}) {
  return (
    <div className="estudio-next-row" role="group" aria-label={label}>
      {options.map(option => (
        <button key={String(option.id)} type="button" aria-pressed={option.id === value} onClick={() => onChange(option.id)}>
          <span>{option.label}</span>
          {option.detail ? <small>{option.detail}</small> : null}
        </button>
      ))}
    </div>
  );
}

/**
 * «Ajustes de la próxima pieza» (boceto v3): en el compositor de Estudio, un chip con el resumen
 * («Vídeo · 16:9 · Calidad media») que abre el panel para elegir imagen o vídeo, horizontal o vertical y la
 * calidad. Se guarda al momento y el servidor lo aplica al preparar la pieza; no cotiza ni crea nada.
 */
export function EstudioNextPiece() {
  const [value, setValue] = useState<EstudioNextPiece>(DEFAULT_NEXT_PIECE);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const panelId = useId();
  const wrapper = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    getEstudioNextPiece(ctrl.signal).then(setValue).catch(() => undefined);
    return () => ctrl.abort();
  }, []);

  useEffect(() => {
    if (!open) return undefined;
    const onPointer = (event: PointerEvent) => {
      if (event.target instanceof Node && wrapper.current?.contains(event.target)) return;
      setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setOpen(false); };
    document.addEventListener('pointerdown', onPointer);
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('pointerdown', onPointer); document.removeEventListener('keydown', onKey); };
  }, [open]);

  const change = (next: Partial<EstudioNextPiece>) => {
    const previous = value;
    const updated = { ...value, ...next };
    setValue(updated);
    setError(null);
    saveEstudioNextPiece(updated).then(setValue).catch(() => {
      setValue(previous);
      setError('No se pudo guardar. Inténtalo de nuevo.');
    });
  };

  const count = value.count ?? 1;

  return (
    <div className="estudio-next" ref={wrapper}>
      <button type="button" className="estudio-next-chip" aria-expanded={open} aria-controls={panelId}
        aria-label={`Ajustes de la próxima pieza: ${nextPieceLabel(value)}`} onClick={() => setOpen(current => !current)}>
        <SlidersHorizontal size={15} strokeWidth={1.8} aria-hidden="true" />
        <span>{nextPieceLabel(value)}</span>
        <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
      </button>
      {open ? (
        <section className="estudio-next-panel" id={panelId} role="dialog" aria-label="Ajustes de la próxima pieza">
          <p className="estudio-next-title">Ajustes de la próxima pieza</p>
          <Choice label="Tipo" options={KINDS} value={value.kind} onChange={kind => change({ kind })} />
          <Choice label="Proporción" options={ASPECTS} value={value.aspect} onChange={aspect => change({ aspect })} />
          {value.kind === 'video' ? (
            <Choice label="Duración del plano" options={value.durations.map(d => ({ id: d, label: `${d} s` }))}
              value={value.duration} onChange={duration => change({ duration })} />
          ) : null}
          <Choice label="Calidad" options={QUALITIES} value={value.quality} onChange={quality => change({ quality })} />
          <Choice label="Versiones" options={COUNTS} value={count} onChange={next => change({ count: next })} />
          <p className="estudio-next-note">
            {value.estimateEur ? (
              <strong className="estudio-next-price">
                Como máximo ≈ {value.estimateEur.replace('.', ',')} € por pieza{count > 1 ? ` (≈ ${totalEur(value.estimateEur, count)} € las ${count} versiones)` : ''}.{' '}
              </strong>
            ) : null}
            {value.kind === 'video'
              ? `Cada plano dura hasta ${Math.max(...value.durations)} s. Para un vídeo más largo, Uony une varios planos en el montaje. `
              : 'Uony preparará una imagen, no un vídeo. '}El precio exacto te lo da Uony en la tarjeta antes de crear; lo paga tu proyecto de Google.
          </p>
          {error ? <p className="estudio-next-error" role="alert">{error}</p> : null}
        </section>
      ) : null}
    </div>
  );
}
