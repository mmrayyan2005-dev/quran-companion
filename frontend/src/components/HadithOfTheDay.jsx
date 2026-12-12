import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';

// Nawawi's 40 Hadith (numbered 1 to 42 in the database): short, well known, and
// easy to read in a small card. The day's pick rotates through them.
const COLLECTION = 'nawawi';
const COLLECTION_NAME = "Nawawi's 40 Hadith";
const TOTAL = 42;
const PREVIEW_CHARS = 320;

function todaysNumber() {
  const d = new Date();
  const day = Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
  return (day % TOTAL) + 1;
}

// Long hadiths show a short preview first; "Read full hadith" opens the rest in place.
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

export default function HadithOfTheDay() {
  const [hadith, setHadith] = useState(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getHadith(COLLECTION, todaysNumber())
      .then((h) => {
        if (!cancelled && h && h.text_english) setHadith(h);
      })
      .catch(() => {
        /* no card if it can't load; the rest of the home page is unaffected */
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!hadith) return null;

  const full = hadith.text_english.replace(/\s+/g, ' ').trim();
  const short = preview(full);
  const shown = short && !open ? short : full;
  const grade = (hadith.grade || '').trim();

  return (
    <div className="card" style={{ cursor: 'default', margin: '1rem 0' }}>
      <span className="eyebrow">Hadith of the day</span>
      <p style={{ margin: '0.7rem 0', lineHeight: 1.6 }}>{shown}</p>
      {short && (
        <button
          type="button"
          className="muted"
          onClick={() => setOpen((o) => !o)}
          style={{
            background: 'none',
            border: 'none',
            padding: 0,
            marginBottom: '0.6rem',
            fontSize: '0.85rem',
            cursor: 'pointer',
            textDecoration: 'underline',
          }}
        >
          {open ? 'Show less' : 'Read full hadith'}
        </button>
      )}
      <div>
        <Link to={`/hadith/${COLLECTION}`} className="muted" style={{ fontSize: '0.85rem' }}>
          {COLLECTION_NAME} · No. {hadith.hadith_number} &rarr;
        </Link>
        {grade && <span style={gradeStyle(grade)}>{grade}</span>}
      </div>
    </div>
  );
}
