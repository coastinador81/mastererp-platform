/**
 * Skills de Uony (17-12-2026, como en Claude): instrucciones guardadas que Uony usa para tareas concretas.
 *
 *   GET    /api/uony/skills                  → {skills: [{name, title, description, origin, enabled, updatedAt?}]}
 *   POST   /api/uony/skills  multipart file  → 201 {skill} (un SKILL.md o el .zip de una skill)
 *   PATCH  /api/uony/skills/{name}           → {skill} ({enabled})
 *   DELETE /api/uony/skills/{name}           → 204 (solo las propias)
 *   GET    /api/uony/skills/{name}/download  → el SKILL.md
 *
 * origin «uonify» = catálogo de Uonify (se desactiva, no se borra); «own» = subida por el cliente.
 */
export interface UonySkill {
  name: string;
  title: string;
  description: string;
  origin: 'uonify' | 'own';
  enabled: boolean;
}

const NAME = /^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$/;
const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null;

/** Copia solo los campos esperados y descarta lo que no encaje (falla cerrado). */
export function skillOf(value: unknown): UonySkill | null {
  if (!isRecord(value)) return null;
  const { name, title, description, origin, enabled } = value;
  if (typeof name !== 'string' || !NAME.test(name) || typeof title !== 'string' || typeof description !== 'string'
    || (origin !== 'uonify' && origin !== 'own') || typeof enabled !== 'boolean') return null;
  return { name, title, description, origin, enabled };
}

export function skillsOf(value: unknown): UonySkill[] {
  const list = isRecord(value) && Array.isArray(value.skills) ? value.skills : [];
  return list.map(skillOf).filter((skill): skill is UonySkill => skill !== null);
}

/** Lo que acepta «Subir skill». */
export const SKILL_ACCEPT = '.md,.zip,text/markdown,application/zip';
export const SKILL_MAX_BYTES = 512 * 1024;
