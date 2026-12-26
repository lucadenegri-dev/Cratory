import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";

import { it as dict } from "@/lib/i18n/it";
import type { Track } from "@/lib/api";

/* Un lead salvato dal dig (Bandcamp, Discogs) o aggiunto a mano porta con sé il
   link da cui viene, in `Track.url`. Finché l'app mostrava un link solo per
   Spotify e SoundCloud, quel link restava nel database senza un posto dove
   cliccarlo: il lead andava riascoltato cercandolo di nuovo a mano. */

let query = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
  usePathname: () => "/tracks",
  useSearchParams: () => query,
}));

const apiGet = vi.fn();
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  apiGet: (...a: unknown[]) => apiGet(...a),
  transitions: () => Promise.resolve([]),
}));

const { default: TrackPage } = await import("@/app/tracks/page");
const { TrackStateIcons } = await import("@/components/track-state-icons");
const { PlayerProvider } = await import("@/lib/player");

const BANDCAMP = "https://wajang.bandcamp.com/album/lightship";
const DISCOGS = "https://www.discogs.com/release/366942-DJ-Mastra-Minibar-EP";
const YOUTUBE = "https://www.youtube.com/watch?v=cHqiKzusDrw";
const SPOTIFY = "https://open.spotify.com/track/376jBj8aZpP0rzDBaQBHzm";
const SOUNDCLOUD = "https://soundcloud.com/tewo-rina/chromatic-vision";

function traccia(over: Partial<Track>): Track {
  return {
    id: 9, artist: "Siu Mata & Cardozo", title: "Lightship", album: null, genre: null,
    year: null, label: null, bpm: null, camelot_key: null, energy: null,
    duration_seconds: null, status: "imported", source_type: "manual", platform: "manual",
    has_local_file: false, archived: false, playlists: [], rating: null,
    url: null, spotify_url: null,
    ...over,
  } as unknown as Track;
}

afterEach(cleanup);

describe("icone di stato in riga, il link salvato sul lead", () => {
  const rendi = (t: Track) => render(<PlayerProvider><TrackStateIcons track={t} /></PlayerProvider>);
  const links = () => screen.queryAllByRole("link") as HTMLAnchorElement[];

  it("un lead Bandcamp mostra un link che apre la pagina salvata", () => {
    rendi(traccia({ url: BANDCAMP }));
    expect(links().map((a) => a.getAttribute("href"))).toEqual([BANDCAMP]);
    expect(links()[0].getAttribute("target")).toBe("_blank");
    expect(links()[0].getAttribute("title")).toBe(dict.tracks.openSavedLink("wajang.bandcamp.com"));
  });

  it("nel titolo del link il sito compare senza www", () => {
    rendi(traccia({ url: DISCOGS }));
    expect(links().map((a) => a.getAttribute("href"))).toEqual([DISCOGS]);
    expect(links()[0].getAttribute("title")).toBe(dict.tracks.openSavedLink("discogs.com"));
  });

  it("una traccia Spotify resta con il solo link Spotify, non due", () => {
    rendi(traccia({ platform: "spotify", source_type: "spotify", url: SPOTIFY, spotify_url: SPOTIFY }));
    expect(links().map((a) => a.getAttribute("title"))).toEqual([dict.tracks.openOnSpotify]);
  });

  it("una traccia SoundCloud resta con il solo link SoundCloud, non due", () => {
    rendi(traccia({ platform: "soundcloud", source_type: "soundcloud", url: SOUNDCLOUD }));
    expect(links().map((a) => a.getAttribute("title"))).toEqual([dict.tracks.openOnSoundcloud]);
  });

  it("un indirizzo che non è http(s) non diventa un link cliccabile", () => {
    rendi(traccia({ url: "javascript:alert(1)" }));
    expect(links()).toEqual([]);
  });

  it("un testo che non è un indirizzo non diventa un link", () => {
    rendi(traccia({ url: "vinile, mercatino di Porta Genova" }));
    expect(links()).toEqual([]);
  });

  it("senza link salvato non compare nessun link", () => {
    rendi(traccia({ url: null }));
    expect(links()).toEqual([]);
  });
});

describe("scheda traccia, il link salvato sul lead", () => {
  async function rendi(t: Track) {
    apiGet.mockResolvedValue(t);
    query = new URLSearchParams("id=9");
    render(<PlayerProvider><TrackPage /></PlayerProvider>);
    await waitFor(() => expect(screen.getByText(dict.tracks.editValues)).toBeTruthy());
  }
  const versoIl = (href: string) =>
    (screen.queryAllByRole("link") as HTMLAnchorElement[]).filter((a) => a.getAttribute("href") === href);

  it("un lead con un video salvato ha un pulsante che lo apre, col nome del sito", async () => {
    await rendi(traccia({ url: YOUTUBE }));
    expect(versoIl(YOUTUBE)).toHaveLength(1);
    expect(versoIl(YOUTUBE)[0].textContent).toContain("youtube.com");
    expect(versoIl(YOUTUBE)[0].getAttribute("target")).toBe("_blank");
  });

  it("una traccia Spotify ha il solo pulsante Spotify, non un doppione", async () => {
    await rendi(traccia({ platform: "spotify", source_type: "spotify", url: SPOTIFY, spotify_url: SPOTIFY }));
    expect(versoIl(SPOTIFY)).toHaveLength(1);
    expect(versoIl(SPOTIFY)[0].textContent).toContain("Spotify");
  });
});
