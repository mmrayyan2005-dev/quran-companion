import { useEffect, useState } from 'react';
import { useParams, Link, useSearchParams } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import TafsirPanel from './TafsirPanel';
import AudioButton from '../components/AudioButton';
import ReadingModeBar from '../components/ReadingModeBar';
import VerseText from '../components/VerseText';
import { UrduAyahButton } from '../components/UrduAudio';
import ListenBar from '../components/ListenBar';
import { saveJuzProgress } from '../readingProgress';

export default function JuzDetail() {
  const { juzNumber } = useParams();
  const [searchParams] = useSearchParams();
  const { isAuthenticated } = useAuth();
  const [verses, setVerses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [savedVerseIds, setSavedVerseIds] = useState(new Set());
  const [memorizingVerseIds, setMemorizingVerseIds] = useState(new Set());

  useEffect(() => {
    setLoading(true);
    api
      .getJuzVerses(juzNumber)
      .then(setVerses)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [juzNumber]);

  // Jump to the ayah in ?surah=S&ayah=A once verses have loaded (used by "Continue reading").
  useEffect(() => {
    const surah = searchParams.get('surah');
    const ayah = searchParams.get('ayah');
    if (!surah || !ayah || verses.length === 0) return;
    const el = document.getElementById(`ayah-${surah}-${ayah}`);
    if (el) el.scrollIntoView({ block: 'start' });
  }, [verses, searchParams]);

  // Remember the ayah near the top of the screen as the reader scrolls.
  useEffect(() => {
    if (verses.length === 0) return undefined;
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            saveJuzProgress(juzNumber, entry.target.dataset.surah, Number(entry.target.dataset.ayah));
          }
        });
      },
      { rootMargin: '0px 0px -70% 0px' }
    );
    document.querySelectorAll('[data-ayah]').forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [verses, juzNumber]);

  async function handleBookmark(verseId) {
    if (!isAuthenticated) return;
    try {
      await api.createBookmark(verseId, null);
      setSavedVerseIds((prev) => new Set(prev).add(verseId));
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleAddToMemorization(verseId) {
    if (!isAuthenticated) return;
    try {
      await api.addToMemorization(verseId);
      setMemorizingVerseIds((prev) => new Set(prev).add(verseId));
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="page">
      <Link to="/" className="muted">&larr; All Juz</Link>
      <h1 style={{ marginTop: '0.75rem' }}>Juz {juzNumber}</h1>
      <ReadingModeBar showLanguage />
      <ListenBar verses={verses.map((item) => item.verse)} scope="Juz" />
      {loading && <p className="muted">Loading verses…</p>}
      {error && <p className="error-text">{error}</p>}

      {verses.map((item) => (
        <div
          key={item.verse.id}
          id={`ayah-${item.verse.surah_id}-${item.verse.ayah_number}`}
          data-ayah={item.verse.ayah_number}
          data-surah={item.verse.surah_id}
          className="card"
          style={{ cursor: 'default', scrollMarginTop: '1rem' }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
            <span className="eyebrow">{item.surah_name_transliteration} · Ayah {item.verse.ayah_number}</span>
            <div style={{ display: 'flex', gap: '0.4rem', flexWrap: 'wrap' }}>
              <AudioButton surahId={item.verse.surah_id} ayahNumber={item.verse.ayah_number} />
              <UrduAyahButton surahId={item.verse.surah_id} ayahNumber={item.verse.ayah_number} />
              {isAuthenticated && (
                <>
                  <button
                    className="btn-secondary"
                    style={{ width: 'auto', padding: '0.3em 0.8em', fontSize: '0.8rem', borderRadius: '999px', whiteSpace: 'nowrap' }}
                    onClick={() => handleAddToMemorization(item.verse.id)}
                    disabled={memorizingVerseIds.has(item.verse.id)}
                  >
                    {memorizingVerseIds.has(item.verse.id) ? 'Memorizing ✦' : '+ Memorize'}
                  </button>
                  <button
                    className="btn-secondary"
                    style={{ width: 'auto', padding: '0.3em 0.8em', fontSize: '0.8rem', borderRadius: '999px', whiteSpace: 'nowrap' }}
                    onClick={() => handleBookmark(item.verse.id)}
                    disabled={savedVerseIds.has(item.verse.id)}
                  >
                    {savedVerseIds.has(item.verse.id) ? 'Saved ✓' : 'Save'}
                  </button>
                </>
              )}
            </div>
          </div>
          <VerseText verse={item.verse} />
          <TafsirPanel verseId={item.verse.id} />
        </div>
      ))}
    </div>
  );
}