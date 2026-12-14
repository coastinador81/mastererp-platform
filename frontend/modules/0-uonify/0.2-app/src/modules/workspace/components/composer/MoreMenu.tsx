import { useEffect, useLayoutEffect, useRef, type ChangeEvent, type RefObject } from 'react';
import { Paperclip } from 'lucide-react';
import { useComposerStore } from '../../hooks/composerStore';
import { useDismissOnPointerDown } from '../../hooks/useDismiss';
import { FILE_UPLOADS_READY, MAX_ATTACHMENT_BYTES } from '../../model/composerOptions';
import { moreMenuPosition, toBox } from '../../model/placement';
import { DOCUMENT_ACCEPT, PHOTO_ACCEPT } from '../../hooks/composerDocuments';

const MORE_LABEL = FILE_UPLOADS_READY ? 'Añadir archivos y más' : 'Más opciones';

/**
 * «+» del compositor (composer-tools.js): añadir fotos o archivos (hasta 10 MB cada
 * uno), que se ven como fichas bajo el texto y se pueden quitar. 13-12 (dueño): fuera
 * «Crear una imagen»; la pieza se elige en el selector de modelos de la barra.
 */
export function MoreButton({ buttonRef, menuId }: { buttonRef: RefObject<HTMLButtonElement | null>; menuId: string }) {
  const open = useComposerStore(state => state.moreOpen);
  return (
    <button
      ref={buttonRef}
      className="composer-plus-button"
      type="button"
      data-composer-more=""
      aria-label={MORE_LABEL}
      aria-expanded={open}
      aria-haspopup="menu"
      aria-controls={menuId}
      data-tooltip={MORE_LABEL}
      data-tooltip-align="start"
      onClick={() => useComposerStore.getState().setMoreOpen(!open)}
    >
      {/* 14-12 (dueño): clip, el icono que todo el mundo reconoce para adjuntar. */}
      <Paperclip size={18} strokeWidth={1.8} aria-hidden="true" />
    </button>
  );
}

export interface MoreMenuProps {
  formRef: RefObject<HTMLFormElement | null>;
  buttonRef: RefObject<HTMLButtonElement | null>;
  menuId: string;
}

export function MoreMenu({ formRef, buttonRef, menuId }: MoreMenuProps) {
  const open = useComposerStore(state => state.moreOpen);
  const menu = useRef<HTMLDivElement>(null);
  const photos = useRef<HTMLInputElement>(null);
  const files = useRef<HTMLInputElement>(null);
  const close = () => useComposerStore.getState().setMoreOpen(false);

  // 14-12 (dueño): se cierra al pulsar en cualquier otro sitio, también dentro del chat (antes solo fuera del
  // compositor) y con Escape. El propio botón no cuenta como fuera: su clic ya lo abre y lo cierra.
  useDismissOnPointerDown(open, [menu, buttonRef], close);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') { close(); buttonRef.current?.focus(); } };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [open, buttonRef]);

  // Justo encima del botón «+», como el panel de uso sobre el suyo.
  useLayoutEffect(() => {
    const element = menu.current;
    const form = formRef.current;
    const button = buttonRef.current;
    if (!open || !element || !form || !button) return;
    const place = moreMenuPosition(toBox(form), toBox(button), element.offsetWidth);
    element.style.left = `${place.left}px`;
    element.style.bottom = `${place.bottom}px`;
    element.querySelector<HTMLElement>('button')?.focus();
  }, [open, formRef, buttonRef]);

  const addFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const store = useComposerStore.getState();
    const accepted: File[] = [];
    for (const file of Array.from(event.target.files ?? [])) {
      if (file.size > MAX_ATTACHMENT_BYTES) {
        store.setStatus(`${file.name} supera el límite de 10 MB.`);
        continue;
      }
      accepted.push(file);
    }
    event.target.value = '';
    if (accepted.length) store.addAttachments(accepted);
  };
  const run = (action: 'photos' | 'files') => {
    close();
    if (action === 'photos') photos.current?.click();
    if (action === 'files') files.current?.click();
  };

  return (
    <>
      <div
        ref={menu}
        className="composer-more-menu"
        id={menuId}
        role="menu"
        aria-label="Añadir al mensaje"
        hidden={!open}
        onKeyDown={event => {
          if (event.key === 'Tab') close();
        }}
      >
        {FILE_UPLOADS_READY && <>
          <button type="button" role="menuitem" data-more-action="photos" onClick={() => run('photos')}>Añadir fotos</button>
          <button type="button" role="menuitem" data-more-action="files" onClick={() => run('files')}>Añadir archivos</button>
        </>}
      </div>
      {FILE_UPLOADS_READY && <>
        <input ref={photos} type="file" accept={PHOTO_ACCEPT} multiple hidden onChange={addFiles} />
        <input ref={files} type="file" accept={`${DOCUMENT_ACCEPT},${PHOTO_ACCEPT}`} multiple hidden onChange={addFiles} />
      </>}
    </>
  );
}

export function Attachments() {
  const attachments = useComposerStore(state => state.attachments);
  const remove = useComposerStore(state => state.removeAttachment);
  return (
    <div className="composer-attachments" aria-label="Archivos añadidos" hidden={!attachments.length}>
      {attachments.map((file, index) => (
        <span key={`${file.name}-${index}`} className="composer-attachment">
          <span>{file.name}</span>
          <button type="button" aria-label={`Quitar ${file.name}`} onClick={() => remove(index)}>
            ×
          </button>
        </span>
      ))}
    </div>
  );
}
