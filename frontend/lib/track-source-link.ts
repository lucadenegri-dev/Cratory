import type { Track } from "@/lib/api";

/** Il link salvato su una traccia (`Track.url`) quando non ha già un suo posto:
 *  Spotify e SoundCloud hanno il proprio glifo, tutto il resto — la pagina
 *  Bandcamp o Discogs di un lead del dig, un video, un link aggiunto a mano —
 *  passa da qui. `null` se non c'è, se è già coperto, o se non è un indirizzo
 *  http(s): l'URL arriva da import e fonti esterne, quindi niente `javascript:`
 *  o testo libero dentro un href. `host` è senza `www.`, per l'etichetta. */
export function trackSourceLink(
  track: Pick<Track, "url" | "spotify_url" | "platform">,
): { href: string; host: string } | null {
  if (!track.url || track.url === track.spotify_url || track.platform === "soundcloud") return null;
  let parsed: URL;
  try {
    parsed = new URL(track.url);
  } catch {
    return null;
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
  return { href: track.url, host: parsed.hostname.replace(/^www\./, "") };
}
