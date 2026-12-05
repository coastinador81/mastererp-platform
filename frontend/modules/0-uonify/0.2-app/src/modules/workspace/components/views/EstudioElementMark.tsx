import { Box, MapPin, Palette } from 'lucide-react';
import type { EstudioElement } from '../../api/estudioElements';

/** Inicial del nombre (los personajes se ven por su inicial, como en el boceto v3). */
export function estudioElementInitial(name: string): string {
  return Array.from(name.trim())[0]?.toLocaleUpperCase('es') ?? '?';
}

/** Marca de un elemento: inicial para personajes; icono de línea fina para productos, lugares y estilos. */
export function EstudioElementMark({ element, size = 18 }: { element: Pick<EstudioElement, 'type' | 'name'>; size?: number }) {
  if (element.type === 'character') return <span className="estudio-element-initial">{estudioElementInitial(element.name)}</span>;
  const Glyph = element.type === 'product' ? Box : element.type === 'place' ? MapPin : Palette;
  return <Glyph size={size} strokeWidth={1.6} aria-hidden="true" />;
}
