import { useEffect, useState } from 'react';

type Release = { component: string; commit: string; built_at: string; workflow_run_id: string };
type Target = { name: string; url: string };

const TARGETS: Target[] = [
  { name: 'Superadmin / Uonify', url: 'https://ai-dev.uonify.com/release.json' },
  { name: 'Ecommerce', url: 'https://ecom-dev.uonify.com/release.json' },
  { name: 'Inventario', url: 'https://inventario-dev.uonify.com/release.json' },
  { name: 'Finanzas', url: 'https://finanzas-dev.uonify.com/release.json' },
  { name: 'Transporte', url: 'https://transporte-dev.uonify.com/release.json' },
  { name: 'NEXUS', url: 'https://nexus-dev.uonify.com/release.json' },
  { name: 'Storefront', url: 'https://tienda-dev.uonify.com/release.json' },
];

export function DeployedVersions() {
  const [releases, setReleases] = useState<Record<string, Release | null>>({});
  useEffect(() => {
    let active = true;
    void Promise.all(TARGETS.map(async target => {
      try {
        const response = await fetch(`${target.url}?t=${Date.now()}`, { cache: 'no-store' });
        if (!response.ok) throw new Error(String(response.status));
        const release = await response.json() as Release;
        if (active) setReleases(current => ({ ...current, [target.name]: release }));
      } catch {
        if (active) setReleases(current => ({ ...current, [target.name]: null }));
      }
    }));
    return () => { active = false; };
  }, []);
  return (
    <section className="adm-panel adm-release-panel" aria-labelledby="adm-release-title">
      <div className="adm-panel-head"><div>
        <h2 id="adm-release-title">Versiones desplegadas</h2>
        <p>El commit se lee del artefacto publicado, después de invalidar y verificar CloudFront.</p>
      </div></div>
      <ul className="adm-release-list">
        {TARGETS.map(target => {
          const loaded = Object.hasOwn(releases, target.name);
          const release = releases[target.name];
          return <li key={target.name}>
            <strong>{target.name}</strong>
            <code>{!loaded ? 'consultando…' : release ? release.commit.slice(0, 12) : 'sin manifiesto'}</code>
            <span>{release?.built_at ? new Date(release.built_at).toLocaleString() : '—'}</span>
          </li>;
        })}
      </ul>
    </section>
  );
}
