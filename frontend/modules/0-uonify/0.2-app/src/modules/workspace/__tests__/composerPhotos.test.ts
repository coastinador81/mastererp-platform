import { describe, expect, it } from 'vitest';
import { onlyPhotos, photosNote } from '../hooks/composerPhotos';

const file = (name: string, type: string) => new File(['x'], name, { type });

describe('fotos del chat (como en Flow)', () => {
  it('solo deja pasar fotos', () => {
    expect(onlyPhotos([file('a.jpg', 'image/jpeg'), file('b.png', 'image/png')])).toBe(true);
    expect(onlyPhotos([file('a.jpg', 'image/jpeg'), file('c.pdf', 'application/pdf')])).toBe(false);
    expect(onlyPhotos([])).toBe(false);
  });
  it('le dice a Uony cuántas fotos adjuntó', () => {
    expect(photosNote('', 1)).toBe('Te he adjuntado 1 foto de mi producto.');
    expect(photosNote('Mejora esta foto', 3)).toBe('Mejora esta foto\n\n(Te he adjuntado 3 fotos de mi producto.)');
  });
});
