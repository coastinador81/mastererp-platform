import type { EstudioCard } from '../model/estudioCard';
import { estudioFilterMatches, estudioMatches, estudioPieceKind } from '../model/estudioLibrary';

// Biblioteca del boceto v3 (11-12-2026): buscar por nombre o producto y filtrar por tipo de pieza.
const card = (title: string, item: string, tags: string[] = []): EstudioCard => ({
  kind: 'plan', threadId: 'estudio-clip:t', title, items: [{ index: 1, title: item, state: 'enCola' }],
  scenes: [{ index: 1, title: 'Escena', tags: tags.map(label => ({ type: 'producto', label })) }],
});

it('cada pieza sabe su tipo por la tarjeta que la pidió', () => {
  expect(estudioPieceKind(card('A', 'Clip'))).toBe('video');
  expect(estudioPieceKind(card('A', 'Imagen'))).toBe('image');
  expect(estudioPieceKind(card('A', 'Voz en off'))).toBe('voice');
  expect(estudioPieceKind(card('A', 'Música'))).toBe('music');
  expect(estudioPieceKind(card('A', 'Clip'), { ...card('A', 'Clip'), mediaKind: 'image' })).toBe('image');
});

it('una imagen creándose ya sale como imagen: el formato del plan manda, no el título de la escena (14-12)', () => {
  const plan = (format: string): EstudioCard => ({ ...card('Reloj', 'Reloj @KheledAutomatic sobre una mesa'), meta: { format, engineLabel: 'x' } });
  expect(estudioPieceKind(plan('Imagen'))).toBe('image');
  expect(estudioPieceKind(plan('Voz en off'))).toBe('voice');
  expect(estudioPieceKind(plan('Música'))).toBe('music');
  expect(estudioPieceKind(plan('Vídeo de un plano'))).toBe('video');
});

it('los filtros separan vídeos, imágenes y voz y música', () => {
  expect(estudioFilterMatches('video', 'all')).toBe(true);
  expect(estudioFilterMatches('image', 'video')).toBe(false);
  expect(estudioFilterMatches('voice', 'audio')).toBe(true);
  expect(estudioFilterMatches('music', 'audio')).toBe(true);
});

it('se busca por nombre o por producto, sin tildes ni @', () => {
  const reloj = card('Anuncio de lujo', 'Imagen', ['Kheled Automatic']);
  expect(estudioMatches(reloj, 'lujo')).toBe(true);
  expect(estudioMatches(reloj, 'kheled')).toBe(true);
  expect(estudioMatches(card('Reloj @KheledAutomatic al atardecer', 'Clip'), '@kheledautomatic')).toBe(true);
  expect(estudioMatches(card('Lámpara', 'Clip'), 'lampara')).toBe(true);
  expect(estudioMatches(reloj, 'lampara')).toBe(false);
});
