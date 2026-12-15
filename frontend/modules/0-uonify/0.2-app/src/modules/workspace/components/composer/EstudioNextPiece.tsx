import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { ChevronDown, SlidersHorizontal } from 'lucide-react';
import {
  DEFAULT_NEXT_PIECE, getEstudioModels, getEstudioNextPiece, nextPieceLabel, saveEstudioNextPiece, totalEur,
  type EstudioModels, type EstudioNextPiece,
} from '../../api/estudioNextPiece';
import '../../styles/estudio-next-piece.css';
import { visibleBottom } from '../../hooks/uiStore';
import { pickerPlacement, toBox } from '../../model/placement';

const PANEL_MAX = 560;

/**
 * 15-12-2026 (dueño, captura): en el inicio la caja del chat está en medio de la pantalla y el panel, abierto hacia
 * arriba con un alto fijo, se salía por arriba y cortaba «Auto (Uony)». Se coloca como los menús de IA: encima si
 * cabe, debajo si hay más sitio, y nunca más alto que el espacio libre (con su propio desplazamiento).
 */
function placePanel(panel: HTMLElement, chip: HTMLElement): void {
  const form = chip.closest('.composer') ?? chip.parentElement ?? chip;
  panel.style.animation = 'none';
  const place = pickerPlacement({
    // El panel cuelga de la caja del chat (no del chip): el sitio libre se mide desde ella, sin tapar la cabecera.
    picker: toBox(form), form: toBox(form), menu: toBox(panel),
    viewportHeight: visibleBottom(), viewportWidth: window.innerWidth,
    scrollHeight: panel.scrollHeight, desired: PANEL_MAX,
    landing: Boolean(form.closest('.focus-hero')),
  });
  panel.style.animation = '';
  panel.classList.toggle('composer-popover-below', place.below);
  panel.style.maxHeight = `${place.maxHeight}px`;
}

const KINDS: { id: EstudioNextPiece['kind']; label: string }[] = [
  { id: 'image', label: 'Imagen' }, { id: 'video', label: 'Vídeo' }, { id: 'voice', label: 'Voz' }, { id: 'music', label: 'Música' },
];
const ASPECTS: { id: EstudioNextPiece['aspect']; label: string }[] = [{ id: '16:9', label: '16:9' }, { id: '9:16', label: '9:16' }];
const KIND_NOTE: Record<EstudioNextPiece['kind'], string> = {
  image: 'Uony preparará una imagen, no un vídeo. ',
  video: '',
  voice: 'Uony preparará una voz en off. ',
  music: 'Uony preparará una música para tus vídeos. ',
};
const eur = (value: string) => `≈ ${value.replace('.', ',')} €`;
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

/** La lista de modelos, como en Flow (12-12): nombre, para qué sirve y precio; «Auto (Uony)» va primero. */
function ModelList({ options, value, onChange }: {
  options: EstudioModels[keyof EstudioModels]; value: string; onChange: (model: string) => void;
}) {
  return (
    <div className="estudio-next-models" role="radiogroup" aria-label="Modelo">
      {options.map(option => (
        <button key={option.id} type="button" role="radio" aria-checked={option.id === value} onClick={() => onChange(option.id)}>
          <span className="estudio-next-model-name">{option.name}</span>
          {option.estimateEur ? <span className="estudio-next-model-price">{eur(option.estimateEur)}</span> : null}
          <small>{option.purpose}</small>
        </button>
      ))}
    </div>
  );
}

/**
 * «Ajustes de la próxima pieza» (boceto v3): en el compositor de Estudio, un chip con el resumen
 * («Vídeo · 16:9 · 8 s · Veo 3.1 Fast») que abre el panel para elegir el tipo de pieza (imagen, vídeo, voz o
 * música), la proporción y el modelo, como en Flow (12-12: fuera Alta/Media/Baja). Se guarda al momento y el
 * servidor lo aplica al preparar la pieza; no cotiza ni crea nada.
 */
export function EstudioNextPiece() {
  const [value, setValue] = useState<EstudioNextPiece>(DEFAULT_NEXT_PIECE);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [models, setModels] = useState<EstudioModels | null>(null);
  const panelId = useId();
  const wrapper = useRef<HTMLDivElement>(null);
  const chip = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    getEstudioNextPiece(ctrl.signal).then(setValue).catch(() => undefined);
    getEstudioModels(ctrl.signal).then(setModels).catch(() => undefined);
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

  useLayoutEffect(() => {
    if (!open) return undefined;
    const place = () => { if (panel.current && chip.current) placePanel(panel.current, chip.current); };
    place();
    window.addEventListener('resize', place);
    return () => window.removeEventListener('resize', place);
  }, [open, models, value.kind]);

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
  const options = models?.[value.kind] ?? [];
  const chosen = options.find(option => option.id === value.model);
  const durations = chosen?.durations.length ? chosen.durations : value.durations;
  const visual = value.kind === 'image' || value.kind === 'video';
  // Al cambiar de tipo se vuelve a «Auto (Uony)»: cada tipo tiene sus propios modelos.
  const changeKind = (kind: EstudioNextPiece['kind']) => change(kind === value.kind ? {} : { kind, model: 'auto', modelName: 'Auto (Uony)' });
  const changeModel = (model: string) => {
    const option = options.find(item => item.id === model);
    const allowed = option?.durations.length ? option.durations : value.durations;
    change({ model, modelName: option?.name, durations: allowed,
      duration: allowed.includes(value.duration) ? value.duration : Math.max(...allowed) });
  };

  return (
    <div className="estudio-next" ref={wrapper}>
      <button ref={chip} type="button" className="estudio-next-chip" aria-expanded={open} aria-controls={panelId}
        aria-label={`Ajustes de la próxima pieza: ${nextPieceLabel(value)}`} data-tooltip={nextPieceLabel(value)} onClick={() => setOpen(current => !current)}>
        <SlidersHorizontal size={15} strokeWidth={1.8} aria-hidden="true" />
        <span>{nextPieceLabel(value)}</span>
        <ChevronDown size={14} strokeWidth={1.8} aria-hidden="true" />
      </button>
      {open ? (
        <section ref={panel} className="estudio-next-panel" id={panelId} role="dialog" aria-label="Ajustes de la próxima pieza">
          <p className="estudio-next-title">Ajustes de la próxima pieza</p>
          <Choice label="Tipo" options={KINDS} value={value.kind} onChange={changeKind} />
          {visual ? <Choice label="Proporción" options={ASPECTS} value={value.aspect} onChange={aspect => change({ aspect })} /> : null}
          {options.length ? <ModelList options={options} value={value.model} onChange={changeModel} /> : null}
          {value.kind === 'video' ? (
            <Choice label="Duración del plano" options={durations.map(d => ({ id: d, label: `${d} s` }))}
              value={value.duration} onChange={duration => change({ duration })} />
          ) : null}
          {visual ? <Choice label="Versiones" options={COUNTS} value={count} onChange={next => change({ count: next })} /> : null}
          <p className="estudio-next-note">
            {visual && value.estimateEur ? (
              <strong className="estudio-next-price">
                Como máximo ≈ {value.estimateEur.replace('.', ',')} € por pieza{count > 1 ? ` (≈ ${totalEur(value.estimateEur, count)} € las ${count} versiones)` : ''}.{' '}
              </strong>
            ) : null}
            {value.kind === 'video'
              ? `Cada plano dura hasta ${Math.max(...durations)} s. Para un vídeo más largo, Uony une varios planos en el montaje. `
              : KIND_NOTE[value.kind]}El precio exacto te lo da Uony en la tarjeta antes de crear; lo paga tu proyecto de Google.
          </p>
          {error ? <p className="estudio-next-error" role="alert">{error}</p> : null}
        </section>
      ) : null}
    </div>
  );
}
