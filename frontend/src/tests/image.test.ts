import { afterEach, describe, expect, it, vi } from 'vitest';
import { compressImageFile } from '../utils/image';

describe('compressImageFile', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('returns non-raster or SVG files unchanged', async () => {
    const svg = new File(['<svg></svg>'], 'logo.svg', { type: 'image/svg+xml' });
    const outSvg = await compressImageFile(svg);
    expect(outSvg).toBe(svg);

    const pdf = new File(['%PDF'], 'menu.pdf', { type: 'application/pdf' });
    const outPdf = await compressImageFile(pdf);
    expect(outPdf).toBe(pdf);
  });

  it('resizes oversized raster images via canvas and shrinks size', async () => {
    const largeBytes = new Uint8Array(5000);
    const input = new File([largeBytes], 'dish.png', { type: 'image/png' });

    const close = vi.fn();
    vi.stubGlobal(
      'createImageBitmap',
      vi.fn(async () => ({ width: 2560, height: 1280, close })),
    );

    const drawImage = vi.fn();
    const fakeCanvas = {
      width: 0,
      height: 0,
      getContext: vi.fn(() => ({ drawImage })),
      toBlob: vi.fn((cb: (b: Blob | null) => void, type: string) => {
        cb(new Blob(['compressed-webp'], { type }));
      }),
    };

    const origCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((tag: string) => {
      if (tag === 'canvas') {
        return fakeCanvas as unknown as HTMLCanvasElement;
      }
      return origCreateElement(tag);
    });

    const result = await compressImageFile(input, { maxDimension: 1280 });
    expect(fakeCanvas.width).toBe(1280);
    expect(fakeCanvas.height).toBe(640);
    expect(drawImage).toHaveBeenCalledOnce();
    expect(close).toHaveBeenCalledOnce();
    expect(result.name).toBe('dish.webp');
    expect(result.type).toBe('image/webp');
    expect(result.size).toBeLessThan(input.size);
  });
});
