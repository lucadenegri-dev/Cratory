import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";

const api = vi.hoisted(() => ({
  getManualSet: vi.fn(),
  getMaterial: vi.fn(),
  insertRows: vi.fn(),
  moveRow: vi.fn(),
  removeRow: vi.fn(),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<object>()),
  ...api,
}));

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: vi.fn() }),
  usePathname: () => "/sets/manual",
  useSearchParams: () => new URLSearchParams("id=7"),
}));

import ManualSetPage from "@/app/sets/manual/page";
import { PlayerProvider } from "@/lib/player";

const mount = () => render(<PlayerProvider><ManualSetPage /></PlayerProvider>);

const track = (id: number, extra = {}) => ({
  id, spotify_id: null, soundcloud_id: null, source_type: "spotify", platform: "spotify",
  title: `Traccia ${id}`, artist: "Artista", album: null, genre: null, year: null,
  duration_seconds: 300, bpm: id === 3 ? null : 124, camelot_key: id === 3 ? null : "8A",
  energy: null, label: null, status: "imported", url: null, isrc: null, playlists: [],
  added_at: null, spotify_url: null, album_art_url: null, has_local_file: true, rating: null, ...extra,
});

const set = (opts: { revision?: number; reserve?: number[] } = {}) => ({
  id: 7, name: "Sabato", kind: "manual", revision: opts.revision ?? 1,
  sources: [{ playlist_id: 3, name: "Deep" }], notes: null,
  track_count: 1, total_file_seconds: 300, can_undo: false, can_redo: false, transitions: [],
  duration: { seconds: 0, incomplete: false, unknown_rows: 0, open_gaps: 0 },
  created_at: "2026-09-19T10:00:00", updated_at: "2026-09-19T10:00:00",
  blocks: [{
    id: 1, name: null, placement: "main" as const, position: 1,
    rows: [{
      id: 10, block_id: 1, position: 1, slot_kind: "track" as const, track: track(1), note: null,
      alternatives: [],
    }],
  }],
  reserve: (opts.reserve ?? []).map((tid, i) => ({
    id: 90 + i, block_id: null, position: i + 1, slot_kind: "track" as const,
    track: track(tid), note: null, alternatives: [],
  })),
});

const material = () => ({
  sources: [{ playlist_id: 3, name: "Deep" }],
  items: [1, 2, 3].map((id) => ({
    track: track(id), in_set: id === 1, from_playlist: true, in_reserve: false,
  })),
});

beforeEach(() => {
  api.getManualSet.mockResolvedValue(set());
  api.getMaterial.mockResolvedValue(material());
});
afterEach(() => {
  cleanup();
  Object.values(api).forEach((f) => f.mockReset());
  push.mockReset();
});

/** Il comando `titolo` sulla riga di materiale della traccia `n`: il pannello
 *  li mostra su ogni riga, quindi prendere il primo del documento colpirebbe
 *  la traccia sbagliata. */
const comandoSuMateriale = (n: number, titolo: string) => {
  const riga = screen.getByTestId("material-panel")
    .querySelectorAll("li");
  const target = Array.from(riga).find((li) => li.textContent?.includes(`Traccia ${n}`));
  return within(target as HTMLElement).getByTitle(titolo);
};

describe("riserva", () => {
  it("mette da parte una traccia del materiale", async () => {
    api.insertRows.mockResolvedValue(set({ revision: 2, reserve: [2] }));
    mount();
    await screen.findAllByText(/Traccia 2/);
    fireEvent.click(comandoSuMateriale(2, "Metti da parte per la serata"));
    await waitFor(() => expect(api.insertRows).toHaveBeenCalledWith(7, {
      expected_revision: 1, track_ids: [2], reserve: true,
    }));
  });

  it("rimette nel percorso una traccia della riserva", async () => {
    api.getManualSet.mockResolvedValue(set({ reserve: [2] }));
    api.moveRow.mockResolvedValue(set({ revision: 2 }));
    mount();
    const riserva = within(await screen.findByTestId("reserve-panel"));
    fireEvent.click(riserva.getByTitle("Rimetti nel percorso"));
    await waitFor(() => expect(api.moveRow).toHaveBeenCalledWith(7, 90, {
      expected_revision: 1, position: 1, to_reserve: false,
    }));
  });

  it("cambiare i filtri del materiale non ferma ciò che sta suonando", async () => {
    // Verifica dichiarata dalla spec per questa tappa: il contesto di ascolto è
    // uno snapshot preso all'avvio, filtrare la lista non lo tocca.
    api.getManualSet.mockResolvedValue(set({ reserve: [2] }));
    mount();
    await screen.findAllByText(/Traccia 1/);
    fireEvent.click(screen.getAllByLabelText("Ascolta")[0]);
    // La traccia 1 e' nel materiale e nel percorso, che dal 2026-10-05 ha il
    // suo tasto: lo stesso ascolto si legge «Ferma» in tutti e due i posti.
    const inAscolto = await screen.findAllByLabelText("Ferma");
    expect(inAscolto.length).toBe(2);

    fireEvent.click(screen.getByText("da parte"));
    await waitFor(() => expect(api.getMaterial).toHaveBeenCalledWith(
      7, expect.objectContaining({ reserved: true }),
    ));
    // Stessa traccia ancora in riproduzione: nessun "Ascolta" al suo posto.
    expect(screen.getAllByLabelText("Ferma").length).toBe(2);
  });
});
