// Remembers where the reader stopped, in this browser only.
// Two separate bookmarks: one for reading by Surah, one for reading by Juz.
const SURAH_KEY = 'last_read';
const JUZ_KEY = 'last_read_juz';

function save(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify({ ...value, at: Date.now() }));
  } catch {
    /* storage unavailable: skip silently */
  }
}

function load(key, isValid) {
  try {
    const p = JSON.parse(localStorage.getItem(key));
    if (p && isValid(p)) return p;
  } catch {
    /* ignore */
  }
  return null;
}

export function saveProgress(surahId, ayahNumber) {
  save(SURAH_KEY, { surahId: Number(surahId), ayahNumber });
}

export function getProgress() {
  return load(SURAH_KEY, (p) => p.surahId && p.ayahNumber);
}

// Juz pages list verses from several surahs, so we keep the surah too.
export function saveJuzProgress(juzNumber, surahId, ayahNumber) {
  save(JUZ_KEY, { juzNumber: Number(juzNumber), surahId: Number(surahId), ayahNumber });
}

export function getJuzProgress() {
  return load(JUZ_KEY, (p) => p.juzNumber && p.surahId && p.ayahNumber);
}
