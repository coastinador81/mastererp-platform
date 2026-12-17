import { createElement, useEffect, useState, type ReactNode } from 'react';

const viewerScript = 'https://ajax.googleapis.com/ajax/libs/model-viewer/4.1.0/model-viewer.min.js';
let viewerReady: Promise<void> | undefined;

function loadViewer() {
  if (customElements.get('model-viewer')) return Promise.resolve();
  return viewerReady ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement('script');
    script.type = 'module';
    script.src = viewerScript;
    script.onload = () => {
      if (customElements.get('model-viewer')) resolve();
      else reject(new Error('Visor 3D no disponible'));
    };
    script.onerror = () => {
      script.remove();
      viewerReady = undefined;
      reject(new Error('No se pudo cargar el visor 3D'));
    };
    document.head.append(script);
  });
}

export function ProductModel({ uri, name, fallback }: { uri?: string; name: string; fallback: ReactNode }) {
  return uri ? <ModelPreview key={uri} uri={uri} name={name} fallback={fallback} /> : <>{fallback}</>;
}

function ModelPreview({ uri, name, fallback }: { uri: string; name: string; fallback: ReactNode }) {
  const [element, setElement] = useState<HTMLElement | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!element) return;
    let active = true;
    const onLoad = () => setLoaded(true);
    const onError = () => setFailed(true);
    element.addEventListener('load', onLoad);
    element.addEventListener('error', onError);
    void loadViewer().then(() => {
      if (active) element.setAttribute('src', uri);
    }, () => {
      if (active) onError();
    });
    return () => {
      active = false;
      element.removeEventListener('load', onLoad);
      element.removeEventListener('error', onError);
    };
  }, [element, uri]);

  return <div style={{ position: 'relative', width: '100%', height: '100%' }}>
    {(!loaded || failed) && fallback}
    {!failed && createElement('model-viewer', {
      ref: setElement,
      alt: `Modelo 3D de ${name}`,
      'camera-controls': '',
      'touch-action': 'pan-y',
      'aria-hidden': !loaded,
      style: {
        position: 'absolute', inset: 0, width: '100%', height: '100%',
        opacity: loaded ? 1 : 0, pointerEvents: loaded ? 'auto' : 'none',
      },
    })}
  </div>;
}
