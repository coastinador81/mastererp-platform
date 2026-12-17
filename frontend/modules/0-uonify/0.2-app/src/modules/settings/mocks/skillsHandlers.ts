import { http } from 'msw';
import { HttpResponse, latency, mock } from '@/shared/mocks/utils';
import { ENDPOINTS } from '../api/endpoints';
import type { UonySkill } from '../model/skills';

/**
 * Skills del cliente (/api/uony/skills), mismo contrato que el backend (uony_skills_routes.py):
 *   GET    /uony/skills                 → { skills: UonySkill[] }
 *   POST   /uony/skills  multipart file → 201 { skill }
 *   PATCH  /uony/skills/:name {enabled} → { skill } · 404
 *   DELETE /uony/skills/:name           → 204
 *   GET    /uony/skills/:name/download  → el SKILL.md
 */
const skills: UonySkill[] = [
  { name: 'ficha-amazon', title: 'Ficha de Amazon', origin: 'own', enabled: true,
    description: 'Escribe la ficha de Amazon con el estilo de mi marca.' },
];
const notFound = () => HttpResponse.json({ error: 'skill_not_found', message: 'Esa skill no existe.' }, { status: 404 });

export const skillsHandlers = [
  http.get(mock(ENDPOINTS.skills), async () => {
    await latency(200);
    return HttpResponse.json({ skills });
  }),
  http.post(mock(ENDPOINTS.skills), async ({ request }) => {
    const file = (await request.formData()).get('file');
    const text = file instanceof File ? await file.text() : '';
    const name = /^name:\s*([a-z0-9-]+)\s*$/m.exec(text)?.[1];
    const description = /^description:\s*"?(.+?)"?\s*$/m.exec(text)?.[1];
    if (!name || !description) return HttpResponse.json({ error: 'skill_header', message: 'Falta la cabecera de la skill (entre dos líneas ---, con name y description).' }, { status: 422 });
    const skill: UonySkill = { name, title: name.replace(/-/g, ' '), description, origin: 'own', enabled: true };
    const index = skills.findIndex(item => item.name === name);
    if (index >= 0) skills[index] = skill; else skills.push(skill);
    return HttpResponse.json({ skill }, { status: 201 });
  }),
  http.patch(mock('/uony/skills/:name'), async ({ params, request }) => {
    const skill = skills.find(item => item.name === params.name);
    if (!skill) return notFound();
    skill.enabled = Boolean(((await request.json()) as { enabled?: boolean }).enabled);
    return HttpResponse.json({ skill });
  }),
  http.delete(mock('/uony/skills/:name'), ({ params }) => {
    const index = skills.findIndex(item => item.name === params.name);
    if (index < 0) return notFound();
    skills.splice(index, 1);
    return new HttpResponse(null, { status: 204 });
  }),
  http.get(mock('/uony/skills/:name/download'), ({ params }) => {
    const skill = skills.find(item => item.name === params.name);
    if (!skill) return notFound();
    return new HttpResponse(`---\nname: ${skill.name}\ndescription: ${skill.description}\n---\n\n# ${skill.title}\n`, { headers: { 'Content-Type': 'text/markdown' } });
  }),
];
