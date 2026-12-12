import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import VerseText from './VerseText';

/*
  One compact card for both daily picks, with two small tabs:
  "Ayah of the day" and "Hadith of the day". It takes the space of one card
  instead of two, so the Surah / Juz lists sit higher on the page.
*/

// [surahId, ayahNumber]. Add or remove pairs freely; the day's pick rotates through the list.
const AYAH_PICKS = [
  [94, 5], [94, 6], [13, 28], [65, 3], [39, 53], [3, 139], [2, 152], [2, 153], [2, 186],
  [2, 286], [14, 7], [55, 13], [93, 3], [29, 69], [40, 60], [3, 173], [49, 13], [112, 1], [2, 255],
];

// Nawawi's 40 Hadith (numbered 1 to 42 in the database).
const HADITH_COLLECTION = 'nawawi';
const HADITH_COLLECTION_NAME = "Nawawi's 40 Hadith";
const HADITH_TOTAL = 42;
const PREVIEW_CHARS = 220;

function dayNumber() {
  const d = new Date();
  return Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
}

function preview(text) {
  if (text.length <= PREVIEW_CHARS) return null;
  const slice = text.slice(0, PREVIEW_CHARS);
  return slice.slice(0, slice.lastIndexOf(' ')) + '…';
}

// Small colored tag for the authenticity grade. Weak grades are checked first so
// "da'if" is never shown in green.
function gradeStyle(grade) {
  const g = grade.toLowerCase();
  let color = '#9a9a9a';
  if (/mawdu|fabricat|forged/.test(g)) color = '#e05252';
  else if (/da.?if|weak/.test(g)) color = '#e0903a';
  else if (/sahih|authentic/.test(g)) color = '#4caf7a';
  else if (/hasan|good/.test(g)) color = '#d4b24a';
  return {
    display: 'inline-block',
    fontSize: '0.72rem',
    padding: '0.1em 0.6em',
    borderRadius: '999px',
    border: `1px solid ${color}`,
    color,
    marginLeft: '0.5rem',
    textTransform: 'capitalize',
    verticalAlign: 'middle',
  };
}

function tabStyle(active) {
  return {
    background: 'none',
    border: 'none',
    borderBottom: `2px solid ${active ? 'var(--gold)' : 'transparent'}`,
    color: active ? 'var(--gold)' : 'var(--parchment-muted)',
    fontFamily: 'var(--font-ui)',
    fontSize: '0.75rem',
    letterSpacing: '0.08em',
    textTransform: 'uppercase',
    padding: '0.2rem 0 0.35rem',
    width: 'auto',
    whiteSpace: 'nowrap',
    cursor: 'pointer',
  };
}

function AyahPane() {
  const [verse, setVerse] = useState(null);
  const [surahName, setSurahName] = useState('');

  useEffect(() => {
    const [surahId, ayahNumber] = AYAH_PICKS[dayNumber() % AYAH_PICKS.length];
    let cancelled = false;
    Promise.all([api.getSurahVerses(surahId), api.listSurahs()])
      .then(([verses, surahs]) => {
        if (cancelled) return;
        const v = verses.find((x) => x.ayah_number === ayahNumber);
        const s = surahs.find((x) => x.id === surahId);
        if (v) setVerse(v);
        if (s) setSurahName(s.name_transliteration);
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, []);

  if (!verse) return <p className="muted">Loading…</p>;
  return (
    <>
      <VerseText verse={verse} />
      <Link
        to={`/surah/${verse.surah_id}?ayah=${verse.ayah_number}`}
        className="muted"
        style={{ fontSize: '0.85rem' }}
      >
        {surahName || `Surah ${verse.surah_id}`} · Ayah {verse.ayah_number} — read in context &rarr;
      </Link>
    </>
  );
}

function HadithPane() {
  const [hadith, setHadith] = useState(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getHadith(HADITH_COLLECTION, (dayNumber() % HADITH_TOTAL) + 1)
      .then((h) => {
        if (cancelled) return;
        if (h && h.text_english) setHadith(h);
        else setFailed(true);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, []);

  if (failed) return <p className="muted">Today's hadith couldn't load.</p>;
  if (!hadith) return <p className="muted">Loading…</p>;

  const full = hadith.text_english.replace(/\s+/g, ' ').trim();
  const short = preview(full);
  const grade = (hadith.grade || '').trim();

  return (
    <>
      <p style={{ margin: '0 0 0.5rem', lineHeight: 1.6 }}>{short && !open ? short : full}</p>
      {short && (
        <button
          type="button"
          className="muted"
          onClick={() => setOpen((o) => !o)}
          style={{
            background: 'none',
            border: 'none',
            padding: 0,
            marginBottom: '0.5rem',
            fontSize: '0.85rem',
            cursor: 'pointer',
            textDecoration: 'underline',
          }}
        >
          {open ? 'Show less' : 'Read full hadith'}
        </button>
      )}
      <div>
        <Link to={`/hadith/${HADITH_COLLECTION}`} className="muted" style={{ fontSize: '0.85rem' }}>
          {HADITH_COLLECTION_NAME} · No. {hadith.hadith_number} &rarr;
        </Link>
        {grade && <span style={gradeStyle(grade)}>{grade}</span>}
      </div>
    </>
  );
}

export default function TodayCard() {
  const [tab, setTab] = useState('ayah');

  return (
    <div className="card" style={{ cursor: 'default', margin: '0.8rem 0', padding: '0.9rem 1rem 1rem' }}>
      <div
        role="tablist"
        style={{ display: 'flex', flexDirection: 'row', flexWrap: 'wrap', gap: '1.1rem', marginBottom: '0.6rem' }}
      >
        <button type="button" role="tab" aria-selected={tab === 'ayah'} style={tabStyle(tab === 'ayah')} onClick={() => setTab('ayah')}>
          Ayah of the day
        </button>
        <button type="button" role="tab" aria-selected={tab === 'hadith'} style={tabStyle(tab === 'hadith')} onClick={() => setTab('hadith')}>
          Hadith of the day
        </button>
      </div>
      {tab === 'ayah' ? <AyahPane /> : <HadithPane />}
    </div>
  );
}