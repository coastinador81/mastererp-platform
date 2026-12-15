import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { api } from '@/shared/api/client';
import { driveApi } from '@/modules/drive';
import * as catalog from '@/modules/catalog';
import * as images from '@/modules/pim-imagenes';
import type { CatalogProduct } from '@/modules/catalog';
import { EstudioDrivePhotos, EstudioProductPhotos, productPhotoUrls } from '../components/views/EstudioPhotoSources';

describe('Nuevo elemento: fotos desde Drive o la ficha', () => {
  it('Drive: entra en carpetas, solo enseña fotos y añade la elegida como archivo', async () => {
    vi.spyOn(driveApi, 'files').mockImplementation(async parent => (parent === 'root'
      ? { files: [{ id: 'f1', name: 'Kheled', mimeType: 'application/vnd.google-apps.folder' }, { id: 'd1', name: 'notas.pdf', mimeType: 'application/pdf' }] }
      : { files: [{ id: 'p1', name: 'reloj.png', mimeType: 'image/png' }] }));
    const select = vi.spyOn(driveApi, 'select').mockResolvedValue({});
    vi.spyOn(api, 'get').mockResolvedValue(new Blob(['x'], { type: 'image/png' }));
    const onPick = vi.fn();
    render(<EstudioDrivePhotos room={3} onPick={onPick} />);
    expect(await screen.findByRole('button', { name: /Kheled/ })).toBeInTheDocument();
    expect(screen.queryByText('notas.pdf')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Kheled/ }));
    fireEvent.click(await screen.findByRole('button', { name: 'reloj.png' }));
    await waitFor(() => expect(onPick).toHaveBeenCalledTimes(1));
    expect(select).toHaveBeenCalledWith('p1');
    const [file] = onPick.mock.calls[0][0] as File[];
    expect(file.name).toBe('reloj.png');
    expect(file.type).toBe('image/png');
  });

  it('ficha: lista productos con fotos y añade la foto elegida', async () => {
    vi.spyOn(catalog, 'listProducts').mockResolvedValue([
      { sku: 'K1', name: 'Kheled Automatic', images: ['https://m.media-amazon.com/a.jpg', { url: 'https://m.media-amazon.com/b.jpg' }] },
      { sku: 'S1', name: 'Sin fotos' },
    ] as CatalogProduct[]);
    vi.spyOn(images, 'fetchImageBlob').mockResolvedValue(new Blob(['x'], { type: 'image/jpeg' }));
    const onPick = vi.fn();
    render(<EstudioProductPhotos room={3} onPick={onPick} />);
    fireEvent.click(await screen.findByRole('button', { name: /Kheled Automatic/ }));
    expect(screen.queryByText('Sin fotos')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Añadir la foto 2 de Kheled Automatic' }));
    await waitFor(() => expect(onPick).toHaveBeenCalledTimes(1));
    expect((onPick.mock.calls[0][0] as File[])[0].name).toBe('Kheled Automatic 2.jpg');
  });

  it('saca las URLs de images[] y de image sin repetir', () => {
    expect(productPhotoUrls({ sku: 'a', name: 'a', image: 'u1', images: ['u1', { link: 'u2' }, 3] } as CatalogProduct)).toEqual(['u1', 'u2']);
  });
});
