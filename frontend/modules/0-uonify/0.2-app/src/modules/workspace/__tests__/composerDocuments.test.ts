import { describe, expect, it } from 'vitest';
import { attachmentsNote, documentType, isPhoto } from '../hooks/composerDocuments';
import { photosNote } from '../hooks/composerPhotos';

const file = (name: string, type: string) => new File(['x'], name, { type });

describe('archivos del «+» del chat (11-12)', () => {
  it('separa fotos de documentos y reconoce el tipo por la extensión', () => {
    expect(isPhoto(file('a.webp', 'image/webp'))).toBe(true);
    expect(isPhoto(file('a.pdf', 'application/pdf'))).toBe(false);
    expect(documentType(file('datos.CSV', 'application/vnd.ms-excel'))).toBe('text/csv');
    expect(documentType(file('precios.xlsx', ''))).toContain('spreadsheetml');
    expect(documentType(file('viejo.xls', 'application/vnd.ms-excel'))).toBeNull();
  });
  it('con solo fotos dice lo mismo que antes (Estudio)', () => {
    expect(attachmentsNote('Mejora esta foto', 2, [])).toBe(photosNote('Mejora esta foto', 2));
  });
  it('nombra los documentos y dónde están para que Uony los lea', () => {
    expect(attachmentsNote('', 0, ['precios.xlsx'])).toBe(
      'Te he adjuntado el archivo «precios.xlsx», guardado en mi carpeta Uonify de Google Drive. Léelo para responderme.');
    expect(attachmentsNote('Resume', 1, ['a.pdf', 'b.xlsx'])).toContain('(Te he adjuntado 1 foto de mi producto. Te he adjuntado los archivos «a.pdf», «b.xlsx», guardados');
  });
});
