import { describe, expect, it } from 'vitest';
import { commandMatches, commandQuery } from '../components/composer/SkillCommands';
import { skillsOf } from '@/modules/settings';
import { skillTitlesOf } from '../model/workspaceState';

const skills = skillsOf({ skills: [
  { name: 'video-cine', title: 'Vídeo de cine', description: 'Vídeo de producto.', origin: 'uonify', enabled: true },
  { name: 'mi-video', title: 'Mi vídeo', description: 'Vídeo de producto.', origin: 'own', enabled: true },
  { name: 'ficha-corta', title: 'Ficha corta', description: 'Ficha.', origin: 'own', enabled: false },
  { name: 'MAL', title: 'x', description: 'x', origin: 'own', enabled: true },
] });

describe('«/» skills en el chat (17-12-2026)', () => {
  it('solo abre al empezar el mensaje con /', () => {
    expect(commandQuery('/vid', 4)).toEqual({ start: 0, query: 'vid' });
    expect(commandQuery('/', 1)).toEqual({ start: 0, query: '' });
    expect(commandQuery('hola /vid', 9)).toBeNull();
    expect(commandQuery('/video-cine haz', 15)).toBeNull();
  });
  it('propone solo las skills del cliente activas y válidas (las internas de Uonify nunca)', () => {
    expect(skills.map(s => s.name)).toEqual(['mi-video', 'ficha-corta']);
    expect(commandMatches(skills, '').map(s => s.name)).toEqual(['mi-video']);
    expect(commandMatches(skills, 'vid').map(s => s.name)).toEqual(['mi-video']);
    expect(commandMatches(skills, 'cine')).toEqual([]);
    expect(commandMatches(skills, 'ficha')).toEqual([]);
  });
  it('la etiqueta «Skill: …» solo acepta títulos cortos', () => {
    expect(skillTitlesOf(['Vídeo de cine'])).toEqual(['Vídeo de cine']);
    expect(skillTitlesOf('x')).toBeUndefined();
    expect(skillTitlesOf([1, ''])).toBeUndefined();
  });
});
