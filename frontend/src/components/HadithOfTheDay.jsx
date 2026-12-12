import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';

// Nawawi's 40 Hadith (numbered 1 to 42 in the database): short, well known, and
// easy to read in a small card. The day's pick rotates through them.
const COLLECTION = 'nawawi';
const COLLECTION_NAME = "Nawawi's 40 Hadith";
const TOTAL = 42;
const MAX_CHARS = 320;

function todaysNumber() {
  const d = new Date();
  const day = Math.floor(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 86400000);
  return (day % TOTAL) + 1;
}

// Keep the card short: cut long hadiths at a word boundary.
function shorten(text) {
  const clean = (text || '').replace(/\s+/g, ' ').trim();
  if (clean.length <= MAX_CHARS) return { text: clean, cut: false };
  const slice = clean.slice(0, MAX_CHARS);
  return { text: slice.slice(0, slice.lastIndexOf(' ')) + '…', cut: true };
}

export default function HadithOfTheDay() {
  const [hadith, setHadith] = useState(null);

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

  const { text, cut } = shorten(hadith.text_english);

  return (
    <div className="card" style={{ cursor: 'default', margin: '1rem 0' }}>
      <span className="eyebrow">Hadith of the day</span>
      <p style={{ margin: '0.7rem 0', lineHeight: 1.6 }}>{text}</p>
      <Link to={`/hadith/${COLLECTION}`} className="muted" style={{ fontSize: '0.85rem' }}>
        {COLLECTION_NAME} · No. {hadith.hadith_number}
        {hadith.grade ? ` · ${hadith.grade}` : ''}
        {cut ? ' — read more' : ''} &rarr;
      </Link>
    </div>
  );
}
