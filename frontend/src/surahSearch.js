// Finds surahs by what a person types: Latin spelling variants (Baqara / Baqarah /
// Al-Baqarah), the English meaning ("cow"), the number ("36"), Arabic letters,
// and small typos ("bakara").

const ARABIC = /[\u0600-\u06ff]/;

// Spelling-proof form: "Al-Baqarah" and "al baqara" both become "albaqara",
// "Yaseen" and "Ya-Sin" both become "yasin".
export function normalize(text) {
  return (text || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
    .map((w) => (w.length >= 3 && w.endsWith('h') ? w.slice(0, -1) : w)) // baqarah -> baqara, nuh -> nu
    .join('')
    .replace(/ee/g, 'i')
    .replace(/oo/g, 'u')
    .replace(/([aeiu])\1+/g, '$1'); // aa -> a, ii -> i, uu -> u
}

function wordsOf(text) {
  return (text || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .split(/[^a-z0-9]+/)
    .filter(Boolean)
    .map(normalize)
    .filter(Boolean);
}

function arabicNormalize(text) {
  return (text || '')
    .replace(/[\u064B-\u065F\u0670\u06D6-\u06ED]/g, '') // vowel marks
    .replace(/[\u0671\u0623\u0625\u0622]/g, '\u0627') // alif variants
    .replace(/\s+/g, '');
}

// number of edits (insert / delete / change a letter) between a and b, giving up past max
function editDistance(a, b, max) {
  if (Math.abs(a.length - b.length) > max) return max + 1;
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i += 1) {
    const cur = [i];
    let rowMin = i;
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost);
      rowMin = Math.min(rowMin, cur[j]);
    }
    if (rowMin > max) return max + 1;
    prev = cur;
  }
  return prev[b.length];
}

export function filterSurahs(surahs, query) {
  const raw = (query || '').trim();
  if (!raw) return surahs;

  // a number: go straight to that surah
  if (/^\d{1,3}$/.test(raw)) {
    const byNumber = surahs.filter((s) => s.id === Number(raw));
    if (byNumber.length) return byNumber;
  }

  // Arabic letters
  if (ARABIC.test(raw)) {
    const q = arabicNormalize(raw);
    return surahs.filter((s) => arabicNormalize(s.name_arabic).includes(q));
  }

  const q = normalize(raw);
  if (!q) return surahs;
  const maxEdits = q.length >= 7 ? 2 : 1;

  const ranked = [];
  surahs.forEach((s) => {
    const nameWords = wordsOf(s.name_transliteration);
    const fullName = nameWords.join('');
    const meaningWords = wordsOf(s.name_english);
    const meaning = meaningWords.join('');

    let rank = null;
    if (nameWords.includes(q) || meaningWords.includes(q) || fullName === q) rank = 0; // "sun" -> The Sun, "nas" -> An-Naas
    else if (nameWords.some((w) => w.startsWith(q)) || fullName.startsWith(q)) rank = 1; // "baq" -> Al-Baqara
    else if (meaningWords.some((w) => w.startsWith(q))) rank = 2; // "cow" -> The Cow
    else if (fullName.includes(q) || meaning.includes(q)) rank = 3;
    else if (q.length >= 4) {
      const close = [...nameWords, fullName, ...meaningWords].some(
        (w) => w.length >= 3 && editDistance(q, w, maxEdits) <= maxEdits
      );
      if (close) rank = 4; // a small typo: "bakara"
    }
    if (rank !== null) ranked.push({ s, rank });
  });

  ranked.sort((a, b) => a.rank - b.rank || a.s.id - b.s.id);
  return ranked.map((r) => r.s);
}
