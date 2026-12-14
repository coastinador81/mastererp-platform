import { describe, expect, it } from 'vitest';
import { estudioElementHandle, type EstudioElement } from '../api/estudioElements';
import { mentionMatches, mentionQuery } from '../components/composer/ElementMentions';

const el = (name: string, type: EstudioElement['type'] = 'product'): EstudioElement =>
  ({ id: '11111111-2222-4333-8444-555555555555', type, name, photoCount: 3 });

describe('@ de Elementos en el chat', () => {
  it('el nombre se cita con @ y sin espacios', () => {
    expect(estudioElementHandle('Kheled Automatic')).toBe('@KheledAutomatic');
    expect(estudioElementHandle('@KheledAutomatic')).toBe('@KheledAutomatic');
  });

  it('detecta la @ que se está escribiendo antes del cursor', () => {
    expect(mentionQuery('Crea una foto de @khe', 21)).toEqual({ start: 17, query: 'khe' });
    expect(mentionQuery('@', 1)).toEqual({ start: 0, query: '' });
    expect(mentionQuery('correo@dominio', 14)).toBeNull();
    expect(mentionQuery('@Kheled y luego', 15)).toBeNull();
  });

  it('filtra por nombre sin importar mayúsculas, acentos ni espacios', () => {
    const list = [el('Kheled Automatic'), el('Playa del Carmen', 'place'), el('Ana', 'character')];
    expect(mentionMatches(list, 'kheledaut').map(e => e.name)).toEqual(['Kheled Automatic']);
    expect(mentionMatches(list, '').length).toBe(3);
  });
});
