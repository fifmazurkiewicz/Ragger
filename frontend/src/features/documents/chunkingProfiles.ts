/** D-101 / ING-07 — etykiety MVP; backend profili poza UI-10 thin. */
export type ChunkProfileId = "structural" | "fixed_size" | "contextual_llm";

export type ChunkProfileCard = {
  id: ChunkProfileId;
  title: string;
  description: string;
  /** Czy backend ma już ten profil (ING-07). */
  available: boolean;
};

export const CHUNK_PROFILE_CARDS: ChunkProfileCard[] = [
  {
    id: "structural",
    title: "Strukturalny + small-to-big",
    description:
      "Sekcje Docling, tabele w całości — domyślny profil ingestu (ING-03).",
    available: true,
  },
  {
    id: "fixed_size",
    title: "Stały rozmiar",
    description: "Tokenowe okna stałej wielkości do porównania (ING-07).",
    available: false,
  },
  {
    id: "contextual_llm",
    title: "Contextual retrieval (LLM)",
    description: "Kontekst sekcji z LLM — wariant benchmarkowy (ING-07).",
    available: false,
  },
];

export const CHUNK_PROFILE_STORAGE_KEY = "ragger.activeChunkProfile.v1";

export function readActiveChunkProfile(): ChunkProfileId {
  try {
    const raw = localStorage.getItem(CHUNK_PROFILE_STORAGE_KEY);
    if (
      raw === "structural" ||
      raw === "fixed_size" ||
      raw === "contextual_llm"
    ) {
      return raw;
    }
  } catch {
    /* optional */
  }
  return "structural";
}

export function saveActiveChunkProfile(id: ChunkProfileId): void {
  try {
    localStorage.setItem(CHUNK_PROFILE_STORAGE_KEY, id);
  } catch {
    /* optional */
  }
}
