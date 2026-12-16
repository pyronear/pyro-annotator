import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import CroppedImageSequence from '@/components/annotation/CroppedImageSequence';
import { BoundingBox } from '@/types/api';
import { apiClient } from '@/services/api';

vi.mock('@/services/api', () => ({
  apiClient: {
    getDetectionImageUrl: vi.fn().mockResolvedValue({ url: 'http://img.test/1.jpg' }),
  },
}));

// jsdom has no canvas 2D context — stub what drawToCanvas touches, at module
// scope so tests can assert on stroke calls.
const ctx2d = {
  clearRect: vi.fn(),
  drawImage: vi.fn(),
  strokeRect: vi.fn(),
  strokeStyle: '',
  lineWidth: 0,
};

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = vi
    .fn()
    .mockReturnValue(ctx2d) as unknown as typeof HTMLCanvasElement.prototype.getContext;

  // Images "load" instantly with fixed dimensions.
  class InstantImage {
    naturalWidth = 1280;
    naturalHeight = 720;
    onload: null | (() => void) = null;
    onerror: null | (() => void) = null;
    set src(_v: string) {
      queueMicrotask(() => this.onload?.());
    }
  }
  vi.stubGlobal('Image', InstantImage as unknown as typeof Image);
});

beforeEach(() => {
  ctx2d.clearRect.mockClear();
  ctx2d.drawImage.mockClear();
  ctx2d.strokeRect.mockClear();
  // Plain mutable properties, not mocks — clear them too, or a test that
  // asserts an absent/default stroke would read the previous test's values.
  ctx2d.strokeStyle = '';
  ctx2d.lineWidth = 0;
});

// 128px-wide bbox in a 1280x720 frame, centered — maxSquareZoom is 2.5.
const BBOXES: BoundingBox[] = [
  { detection_id: 1, xyxyn: [0.45, 0.45, 0.55, 0.55] },
  { detection_id: 2, xyxyn: [0.45, 0.45, 0.55, 0.55] },
];

async function renderLoaded() {
  render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} />);
  await waitFor(() => expect(screen.getByLabelText('Zoom in')).toBeInTheDocument());
}

describe('CroppedImageSequence', () => {
  it('renders a fixed square viewport with corner zoom controls and no reset', async () => {
    await renderLoaded();
    expect(screen.getByTestId('cropped-viewport').className).toContain('aspect-square');
    expect(screen.getByLabelText('Zoom out')).toBeInTheDocument();
    expect(screen.queryByLabelText('Reset zoom')).not.toBeInTheDocument();
    expect(screen.queryByRole('slider')).not.toBeInTheDocument();
  });

  it('isolates the viewport so its overlays cannot outrank the host page', async () => {
    // jsdom computes no stacking order, so the class is as far as this can go
    // — but the class IS the whole fix. Without `isolate` the viewport keeps
    // `z-index: auto`, the zoom pill's z-20 lands in the root stacking
    // context, and on the Localize alert page it tied with (and, being later
    // in the DOM, painted over) the accept-boxes popover dropping onto the
    // loop from the action bar above it.
    await renderLoaded();
    expect(screen.getByTestId('cropped-viewport').className).toContain('isolate');
  });

  it('wheel-zooms over the viewport even though it mounts after loading', async () => {
    // The viewport div does not exist during the loading state — the wheel
    // listener must bind when it appears (callback-ref state), not on mount.
    await renderLoaded();
    expect(screen.getByText('1.0x')).toBeInTheDocument();
    fireEvent.wheel(screen.getByTestId('cropped-viewport'), { deltaY: -100 });
    expect(screen.getByText('1.1x')).toBeInTheDocument();
  });

  it('frames the viewport in the object accent color when given', async () => {
    render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} accentColor="#E4572E" />);
    await waitFor(() => expect(screen.getByLabelText('Zoom in')).toBeInTheDocument());
    const viewport = screen.getByTestId('cropped-viewport');
    expect(viewport.className).toContain('border-2');
    expect(viewport.style.borderColor).toBe('rgb(228, 87, 46)');
  });

  it('starts at 1.0x with zoom-out disabled, and clamps zoom-in at the max', async () => {
    await renderLoaded();
    expect(screen.getByText('1.0x')).toBeInTheDocument();
    expect(screen.getByLabelText('Zoom out')).toBeDisabled();

    // Zoom runs to the flat MAX_ZOOM cap (8x), 0.5 per click from 1.0.
    const zoomIn = screen.getByLabelText('Zoom in');
    for (let i = 0; i < 20; i++) fireEvent.click(zoomIn);
    expect(screen.getByText('8.0x')).toBeInTheDocument();
    expect(zoomIn).toBeDisabled();
  });

  // The size ceiling used to be a Tailwind class. It became a prop so the
  // localize rail could pass a smaller one — every OTHER consumer must keep
  // the sizing it had, which is what the default encodes.
  it('caps the viewport at the classify sizing unless a consumer overrides it', async () => {
    await renderLoaded();
    expect(screen.getByTestId('cropped-viewport').style.maxWidth).toBe('min(380px, 33vh)');
  });

  it('takes a consumer max size, and keeps the accent border alongside it', async () => {
    render(
      <CroppedImageSequence
        bboxes={BBOXES}
        sequenceId={9}
        maxSize="min(100%, 22vh)"
        accentColor="#E4572E"
      />
    );
    await waitFor(() => expect(screen.getByLabelText('Zoom in')).toBeInTheDocument());

    const viewport = screen.getByTestId('cropped-viewport');
    expect(viewport.style.maxWidth).toBe('min(100%, 22vh)');
    // Both live on the same inline style object — one must not clobber the other.
    expect(viewport.style.borderColor).toBe('rgb(228, 87, 46)');
  });

  // The loop is disclosed inside the localize rail, which is a fixed-height
  // scroller. A blanket preventDefault would trap the wheel there: at the
  // clamp there is no zoom left to give, so the event has to fall through and
  // let the container scroll.
  it('stops swallowing the wheel once zoom is clamped, so its scroller keeps scrolling', async () => {
    await renderLoaded();

    const viewport = screen.getByTestId('cropped-viewport');
    // At MIN_ZOOM already: wheeling further out changes nothing.
    expect(screen.getByText('1.0x')).toBeInTheDocument();
    expect(fireEvent.wheel(viewport, { deltaY: 100, cancelable: true })).toBe(true);

    // A wheel that DOES move the zoom is still consumed.
    expect(fireEvent.wheel(viewport, { deltaY: -100, cancelable: true })).toBe(false);
    expect(screen.getByText('1.1x')).toBeInTheDocument();
  });

  it('reports the loop position through onFrameChange as the animation advances', async () => {
    const onFrameChange = vi.fn();
    render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} onFrameChange={onFrameChange} />);

    // Reports the starting frame immediately on mount (before images load).
    await waitFor(() => expect(onFrameChange).toHaveBeenCalledWith(0, 1));
    // The 200ms interval advances the loop; BBOXES[1] is detection 2.
    await waitFor(() => expect(onFrameChange).toHaveBeenCalledWith(1, 2), { timeout: 2000 });
  });

  describe('winner box overlay', () => {
    // Geometry pinned by hand: bbox 0.45–0.55 of 1280x720 → 576,324–704,396
    // in image px (side 128). Default crop side = 128 * CONTEXT_FACTOR(3) =
    // 384, centred at (640,360) → crop x=448, y=168. On the 840px canvas the
    // box lands at x=(576-448)/384*840=280, y=(324-168)/384*840=341.25,
    // w=128/384*840=280, h=72/384*840=157.5.
    it('strokes the frame boxes on the crop in the accent color when showBoxes is set', async () => {
      render(
        <CroppedImageSequence bboxes={BBOXES} sequenceId={9} accentColor="#E4572E" showBoxes />
      );
      await waitFor(() => expect(ctx2d.strokeRect).toHaveBeenCalled());
      expect(ctx2d.strokeRect).toHaveBeenCalledWith(
        expect.closeTo(280, 3),
        expect.closeTo(341.25, 3),
        expect.closeTo(280, 3),
        expect.closeTo(157.5, 3)
      );
      expect(ctx2d.strokeStyle).toBe('#E4572E');
      expect(ctx2d.lineWidth).toBe(4);
    });

    it('plays a cleared frame but draws no box on it — that is the recorded answer', async () => {
      render(
        <CroppedImageSequence
          bboxes={[{ ...BBOXES[0], cleared: true }]}
          sequenceId={9}
          accentColor="#E4572E"
          showBoxes
        />
      );
      // The frame is in the loop (dropping it made the track jump a hole)...
      await waitFor(() => expect(ctx2d.drawImage).toHaveBeenCalled());
      // ...but nothing is drawn on it.
      expect(ctx2d.strokeRect).not.toHaveBeenCalled();
    });

    it('keeps a cleared box out of the crop framing — it is usually not the object', async () => {
      // The reason to clear is often that the model boxed something else
      // entirely; averaging that in would drag the crop off the plume.
      // Same geometry as the plain overlay test, plus a far-corner cleared
      // box that must not move the window.
      render(
        <CroppedImageSequence
          bboxes={[BBOXES[0], { detection_id: 1, xyxyn: [0.9, 0.9, 0.99, 0.99], cleared: true }]}
          sequenceId={9}
          accentColor="#E4572E"
          showBoxes
        />
      );
      await waitFor(() => expect(ctx2d.strokeRect).toHaveBeenCalled());
      expect(ctx2d.strokeRect).toHaveBeenCalledWith(
        expect.closeTo(280, 3),
        expect.closeTo(341.25, 3),
        expect.closeTo(280, 3),
        expect.closeTo(157.5, 3)
      );
    });

    it('draws no boxes without showBoxes', async () => {
      await renderLoaded();
      await waitFor(() => expect(ctx2d.drawImage).toHaveBeenCalled());
      expect(ctx2d.strokeRect).not.toHaveBeenCalled();
    });

    // A multi-box detection appears as consecutive identical loop entries
    // (one image per box); each frame must draw the detection's FULL set or
    // the loop flickers between boxes on identical images.
    it('draws every box of the current detection, not just the entry being looped', async () => {
      const twoBoxes: BoundingBox[] = [
        { detection_id: 1, xyxyn: [0.45, 0.45, 0.55, 0.55] },
        { detection_id: 1, xyxyn: [0.45, 0.45, 0.5, 0.5] },
      ];
      render(<CroppedImageSequence bboxes={twoBoxes} sequenceId={9} showBoxes />);
      await waitFor(() => expect(ctx2d.strokeRect).toHaveBeenCalled());
      // Averaged bbox [0.45,0.45,0.525,0.525] → crop x=480, y=207, size=288.
      expect(ctx2d.strokeRect).toHaveBeenCalledWith(
        expect.closeTo(280, 2),
        expect.closeTo(341.25, 2),
        expect.closeTo(373.333, 2),
        expect.closeTo(210, 2)
      );
      expect(ctx2d.strokeRect).toHaveBeenCalledWith(
        expect.closeTo(280, 2),
        expect.closeTo(341.25, 2),
        expect.closeTo(186.667, 2),
        expect.closeTo(105, 2)
      );
      // No accentColor passed: the overlay falls back to the fixed orange.
      expect(ctx2d.strokeStyle).toBe('#f97316');
    });

    // Pins that the overlay rides the SAME crop rect as the image under zoom
    // — a refactor that computed the overlay's rect separately would slip
    // past the 1x tests, where both derivations coincide.
    it('keeps the boxes glued to the crop when zoomed', async () => {
      render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} showBoxes />);
      await waitFor(() => expect(ctx2d.strokeRect).toHaveBeenCalled());

      ctx2d.strokeRect.mockClear();
      fireEvent.click(screen.getByLabelText('Zoom in'));

      // 1.5x shrinks the crop side to 384/1.5=256 → crop x=512, y=232. The
      // box now maps to x=(576-512)/256*840=210, y=(324-232)/256*840=301.875,
      // w=128/256*840=420, h=72/256*840=236.25.
      await waitFor(() =>
        expect(ctx2d.strokeRect).toHaveBeenCalledWith(
          expect.closeTo(210, 3),
          expect.closeTo(301.875, 3),
          expect.closeTo(420, 3),
          expect.closeTo(236.25, 3)
        )
      );
    });
  });

  describe('platform crops', () => {
    afterEach(() => {
      vi.mocked(apiClient.getDetectionImageUrl).mockResolvedValue({
        url: 'http://img.test/1.jpg',
      });
    });

    it('plays the platform crops whole, without zoom, when every frame has one', async () => {
      vi.mocked(apiClient.getDetectionImageUrl).mockResolvedValue({
        url: 'http://img.test/1.jpg',
        crop_url: 'http://img.test/crop.jpg',
      });
      render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} preferPlatformCrop />);
      await waitFor(() => expect(ctx2d.drawImage).toHaveBeenCalled());

      expect(ctx2d.drawImage).toHaveBeenLastCalledWith(expect.anything(), 0, 0, 840, 840);
      expect(screen.getByLabelText('Zoom in')).not.toBeVisible();
    });

    it('lets the annotator switch back to the zoomable frame crop', async () => {
      vi.mocked(apiClient.getDetectionImageUrl).mockResolvedValue({
        url: 'http://img.test/1.jpg',
        crop_url: 'http://img.test/crop.jpg',
      });
      render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} preferPlatformCrop />);
      fireEvent.click(await screen.findByRole('button', { name: 'Platform crop' }));

      expect(await screen.findByRole('button', { name: 'Frame crop' })).toBeInTheDocument();
      await waitFor(() => expect(ctx2d.drawImage.mock.lastCall).toHaveLength(9));
      expect(screen.getByLabelText('Zoom in')).toBeVisible();
    });

    it('keeps cropping the frame when a single platform crop is missing', async () => {
      vi.mocked(apiClient.getDetectionImageUrl)
        .mockResolvedValueOnce({ url: 'http://img.test/1.jpg', crop_url: 'http://img.test/c.jpg' })
        .mockResolvedValueOnce({ url: 'http://img.test/2.jpg', crop_url: null });
      render(<CroppedImageSequence bboxes={BBOXES} sequenceId={9} preferPlatformCrop />);
      await waitFor(() => expect(ctx2d.drawImage).toHaveBeenCalled());

      expect(ctx2d.drawImage.mock.lastCall).toHaveLength(9);
      expect(screen.getByLabelText('Zoom in')).toBeVisible();
      expect(screen.queryByRole('button', { name: /crop$/ })).not.toBeInTheDocument();
    });
  });
});
