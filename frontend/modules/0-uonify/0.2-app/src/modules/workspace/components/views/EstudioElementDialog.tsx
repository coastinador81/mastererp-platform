import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import clsx from 'clsx';
import { HardDrive, Package, Upload, X } from 'lucide-react';
import { Button, Dialog } from '@/shared/ui';
import {
  ESTUDIO_ELEMENT_LABELS, estudioElementHandle, ESTUDIO_ELEMENT_MAX_PHOTOS, ESTUDIO_ELEMENT_NAME_MAX, ESTUDIO_ELEMENT_TYPES,
  estudioElementServerError, estudioPhotoProblem, httpEstudioElementsClient, validateEstudioElementDraft,
  type EstudioElement, type EstudioElementDraftErrors, type EstudioElementType, type EstudioElementsClient,
} from '../../api/estudioElements';
import { ESTUDIO_UPLOAD_ACCEPT, ESTUDIO_UPLOAD_MAX_MB } from '../../api/estudioUploads';
import { EstudioDrivePhotos, EstudioProductPhotos } from './EstudioPhotoSources';

interface Photo { key: number; file: File; url: string }

/** Aviso del boceto v3 (personas adultas habilitadas, 11-12-2026): una persona real necesita su permiso. */
export const ESTUDIO_CHARACTER_NOTE = 'Para usar a una persona real necesitas su permiso. Solo personas adultas.';

/**
 * Diálogo «Nuevo elemento» (boceto v3, paso 4.1): tipo, nombre y de 1 a 3 fotos subidas desde el equipo. Paso 5
 * (15-12-2026): también «Desde Drive» y «Fotos de la ficha» (EstudioPhotoSources). «Genéralo con Uony» no se pinta. Valida en el cliente
 * (el servidor vuelve a validarlo todo) y envía un único POST multipart; no llama a ningún modelo ni cobra nada.
 * Se monta al abrirse y se desmonta al cerrarse: cada apertura empieza en blanco.
 */
export function EstudioElementDialog({ client = httpEstudioElementsClient, onClose, onCreated }: {
  client?: EstudioElementsClient;
  onClose: () => void;
  onCreated: (element: EstudioElement) => void;
}) {
  const ids = useId();
  const [type, setType] = useState<EstudioElementType | null>(null);
  const [name, setName] = useState('');
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [errors, setErrors] = useState<EstudioElementDraftErrors>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const nextKey = useRef(0);
  const urls = useRef<string[]>([]);
  const controller = useRef<AbortController | null>(null);

  // Al cerrar: se liberan las vistas previas locales y se cancela un envío a medias.
  useEffect(() => () => {
    urls.current.forEach(url => URL.revokeObjectURL(url));
    controller.current?.abort();
  }, []);

  const [source, setSource] = useState<'drive' | 'product' | null>(null);
  const choose = (list: FileList | File[] | null) => {
    const chosen = Array.from(list ?? []);
    if (input.current) input.current.value = '';
    if (!chosen.length) return;
    const room = ESTUDIO_ELEMENT_MAX_PHOTOS - photos.length;
    const problem = chosen.map(estudioPhotoProblem).find(Boolean);
    const valid = chosen.filter(file => !estudioPhotoProblem(file));
    const added = valid.slice(0, Math.max(room, 0)).map(file => {
      const url = URL.createObjectURL(file);
      urls.current.push(url);
      return { key: nextKey.current++, file, url };
    });
    setPhotos(current => [...current, ...added]);
    const tooMany = valid.length > room ? `Como máximo ${ESTUDIO_ELEMENT_MAX_PHOTOS} fotos: se han quedado fuera las que sobraban.` : undefined;
    setErrors(current => ({ ...current, files: problem ?? tooMany }));
  };

  const remove = (photo: Photo) => {
    URL.revokeObjectURL(photo.url);
    urls.current = urls.current.filter(url => url !== photo.url);
    setPhotos(current => current.filter(item => item.key !== photo.key));
    setErrors(current => ({ ...current, files: undefined }));
  };

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    if (saving) return;
    const draft = { type, name, files: photos.map(photo => photo.file) };
    const found = validateEstudioElementDraft(draft);
    setErrors(found);
    setGeneral(null);
    if (found.type || found.name || found.files) return;
    controller.current = new AbortController();
    setSaving(true);
    try {
      const element = await client.create(draft, controller.current.signal);
      onCreated(element);
    } catch (error) {
      if (controller.current?.signal.aborted) return;
      const { field, message } = estudioElementServerError(error);
      if (field === 'general') setGeneral(message);
      else setErrors({ [field]: message });
      setSaving(false);
    }
  };

  const formId = `${ids}-form`;
  const errorId = (field: string) => `${ids}-${field}-error`;
  const room = ESTUDIO_ELEMENT_MAX_PHOTOS - photos.length;
  return (
    <Dialog open onClose={() => { if (!saving) onClose(); }} dismissible={!saving} title="Nuevo elemento"
      description="Lo podrás usar en cualquier pieza por su nombre." className="estudio-element-dialog"
      footer={(
        <>
          <Button variant="outline" onClick={onClose} disabled={saving}>Cancelar</Button>
          <Button variant="primary" type="submit" form={formId} loading={saving} disabled={saving}>Guardar elemento</Button>
        </>
      )}>
      <form id={formId} className="estudio-element-form" noValidate onSubmit={event => void submit(event)}>
        {general ? <p className="estudio-element-alert" role="alert">{general}</p> : null}
        <fieldset aria-describedby={errors.type ? errorId('type') : undefined}>
          <legend>Tipo</legend>
          <div className="estudio-element-types">
            {ESTUDIO_ELEMENT_TYPES.map((option, index) => (
              <button key={option} type="button" data-autofocus={index === 0 ? true : undefined} className={clsx('estudio-element-type', option === type && 'is-selected')}
                aria-pressed={option === type} disabled={saving}
                onClick={() => { setType(option); setErrors(current => ({ ...current, type: undefined })); }}>
                {ESTUDIO_ELEMENT_LABELS[option].one}
              </button>
            ))}
          </div>
          {errors.type ? <p id={errorId('type')} className="estudio-element-error">{errors.type}</p> : null}
          {type === 'character' ? <p className="estudio-element-hint">{ESTUDIO_CHARACTER_NOTE}</p> : null}
        </fieldset>

        <div className="estudio-element-field">
          <label htmlFor={`${ids}-name`}>Nombre</label>
          <input id={`${ids}-name`} type="text" value={name} maxLength={ESTUDIO_ELEMENT_NAME_MAX} autoComplete="off" disabled={saving}
            aria-invalid={errors.name ? true : undefined} aria-describedby={errors.name ? errorId('name') : undefined}
            onChange={event => { setName(event.target.value.replace(/^@+/, '')); setErrors(current => ({ ...current, name: undefined })); }} />
          {errors.name ? <p id={errorId('name')} className="estudio-element-error">{errors.name}</p>
            : name.trim() ? <p className="estudio-element-hint">En el chat: {estudioElementHandle(name.trim())}</p> : null}
        </div>

        <fieldset aria-describedby={errors.files ? errorId('files') : `${ids}-files-hint`}>
          <legend>Fotos <span>· de 1 a {ESTUDIO_ELEMENT_MAX_PHOTOS}</span></legend>
          {photos.length ? (
            <ul className="estudio-element-photos">
              {photos.map((photo, index) => (
                <li key={photo.key}>
                  <img src={photo.url} alt={`Foto ${index + 1}: ${photo.file.name}`} />
                  <button type="button" className="estudio-element-photo-remove" disabled={saving}
                    aria-label={`Quitar la foto ${index + 1}`} onClick={() => remove(photo)}>
                    <X size={14} strokeWidth={2} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          ) : null}
          <input ref={input} id={`${ids}-files`} className="sr-only" type="file" accept={ESTUDIO_UPLOAD_ACCEPT} multiple
            tabIndex={-1} aria-hidden="true" onChange={event => choose(event.target.files)} />
          <button type="button" className="estudio-element-upload" disabled={saving || room <= 0} onClick={() => input.current?.click()}>
            <Upload size={16} strokeWidth={1.8} aria-hidden="true" /> Subir
          </button>
          <button type="button" className={clsx('estudio-element-upload', source === 'drive' && 'is-selected')} aria-pressed={source === 'drive'}
            disabled={saving} onClick={() => setSource(current => (current === 'drive' ? null : 'drive'))}>
            <HardDrive size={16} strokeWidth={1.8} aria-hidden="true" /> Desde Drive
          </button>
          <button type="button" className={clsx('estudio-element-upload', source === 'product' && 'is-selected')} aria-pressed={source === 'product'}
            disabled={saving} onClick={() => setSource(current => (current === 'product' ? null : 'product'))}>
            <Package size={16} strokeWidth={1.8} aria-hidden="true" /> Fotos de la ficha
          </button>
          {source === 'drive' ? <EstudioDrivePhotos room={room} onPick={choose} /> : null}
          {source === 'product' ? <EstudioProductPhotos room={room} onPick={choose} /> : null}
          <p id={`${ids}-files-hint`} className="estudio-element-hint">JPG o PNG, hasta {ESTUDIO_UPLOAD_MAX_MB} MB cada una.</p>
          {errors.files ? <p id={errorId('files')} className="estudio-element-error">{errors.files}</p> : null}
        </fieldset>
      </form>
    </Dialog>
  );
}
