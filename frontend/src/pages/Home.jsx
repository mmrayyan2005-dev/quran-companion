import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../api/client';
import { getProgress, getJuzProgress } from '../readingProgress';
import TodayCard from '../components/TodayCard';
import { filterSurahs } from '../surahSearch';


const JUZ_NUMBERS = Array.from({ length: 30 }, (_, i) => i + 1);

export default function Home() {
  const surahProgress = getProgress();
  const juzProgress = getJuzProgress();
  // Open on whichever way of reading was used most recently.
  const [view, setView] = useState(() =>
    juzProgress && (!surahProgress || juzProgress.at > surahProgress.at) ? 'juz' : 'surah'
  );
  const [surahs, setSurahs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    api
      .listSurahs()
      .then(setSurahs)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const matches = filterSurahs(surahs, query);

  const lastSurah = surahProgress ? surahs.find((s) => s.id === surahProgress.surahId) : null;
  const lastJuzSurah = juzProgress ? surahs.find((s) => s.id === juzProgress.surahId) : null;

  return (
    <div className="page">
      <p className="eyebrow">Quran Study Companion</p>
      <h1>Read</h1>
      <p className="muted">Browse by Surah (chapter) or by Juz (Para) — whichever fits how you're reading.</p>
      <TodayCard /> 

      {view === 'surah' && surahProgress && (
        <Link
          to={`/surah/${surahProgress.surahId}?ayah=${surahProgress.ayahNumber}`}
          className="card"
          style={{ display: 'block', margin: '0.6rem 0', padding: '0.8rem 1rem' }}
        >
          <span className="eyebrow">Continue reading</span>
          <div style={{ marginTop: '0.3rem' }}>
            <strong style={{ fontFamily: 'var(--font-display)' }}>
              {lastSurah ? lastSurah.name_transliteration : `Surah ${surahProgress.surahId}`}
            </strong>
            <span className="muted"> · Ayah {surahProgress.ayahNumber}</span>
          </div>
        </Link>
      )}

      {view === 'juz' && juzProgress && (
        <Link
          to={`/juz/${juzProgress.juzNumber}?surah=${juzProgress.surahId}&ayah=${juzProgress.ayahNumber}`}
          className="card"
          style={{ display: 'block', margin: '0.6rem 0', padding: '0.8rem 1rem' }}
        >
          <span className="eyebrow">Continue reading</span>
          <div style={{ marginTop: '0.3rem' }}>
            <strong style={{ fontFamily: 'var(--font-display)' }}>Juz {juzProgress.juzNumber}</strong>
            <span className="muted">
              {' '}· {lastJuzSurah ? lastJuzSurah.name_transliteration : `Surah ${juzProgress.surahId}`} · Ayah {juzProgress.ayahNumber}
            </span>
          </div>
        </Link>
      )}

      <div style={{ display: 'flex', gap: '0.5rem', margin: '0.8rem 0' }}>
        <button
          className={view === 'surah' ? 'btn' : 'btn-secondary'}
          style={{ width: 'auto', padding: '0.5em 1.2em' }}
          onClick={() => setView('surah')}
        >
          By Surah
        </button>
        <button
          className={view === 'juz' ? 'btn' : 'btn-secondary'}
          style={{ width: 'auto', padding: '0.5em 1.2em' }}
          onClick={() => setView('juz')}
        >
          By Juz (Para)
        </button>
      </div>

      <div className="divider"><span className="divider-mark" /></div>

      {view === 'surah' && (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (matches.length > 0) navigate(`/surah/${matches[0].id}`);
            }}
            style={{ position: 'relative', margin: '0 0 0.8rem' }}
          >
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Find a surah: name, number or meaning"
              aria-label="Search surahs"
              autoComplete="off"
              enterKeyHint="go"
              style={{ width: '100%', boxSizing: 'border-box', paddingRight: '2.4rem' }}
            />
            {query && (
              <button
                type="button"
                onClick={() => setQuery('')}
                aria-label="Clear search"
                style={{
                  position: 'absolute',
                  right: '0.5rem',
                  top: '50%',
                  transform: 'translateY(-50%)',
                  background: 'none',
                  border: 'none',
                  color: 'var(--parchment-muted)',
                  fontSize: '1.3rem',
                  lineHeight: 1,
                  cursor: 'pointer',
                  padding: '0.2rem 0.4rem',
                }}
              >
                &times;
              </button>
            )}
          </form>
          {loading && <p className="muted">Loading surahs…</p>}
          {error && <p className="error-text">Couldn't load surahs: {error}</p>}

          {matches.map((surah) => (
            <Link key={surah.id} to={`/surah/${surah.id}`} className="card" style={{ display: 'block' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                <div>
                  <span className="muted">{surah.id}.</span>{' '}
                  <strong style={{ fontFamily: 'var(--font-display)' }}>{surah.name_transliteration}</strong>
                  <div className="muted">{surah.name_english} · {surah.verse_count} verses</div>
                </div>
                <span className="arabic-text" style={{ fontSize: '1.3rem', lineHeight: 1 }}>
                  {surah.name_arabic}
                </span>
              </div>
            </Link>
          ))}
          {!loading && !error && surahs.length > 0 && matches.length === 0 && (
            <p className="muted">No surah matches "{query}". Try the English meaning or the surah number.</p>
          )}
        </>
      )}

      {view === 'juz' && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(90px, 1fr))', gap: '0.6rem' }}>
          {JUZ_NUMBERS.map((n) => (
            <Link
              key={n}
              to={`/juz/${n}`}
              className="card"
              style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.2rem 0.5rem', margin: 0 }}
            >
              <div style={{ textAlign: 'center' }}>
                <div className="muted" style={{ fontSize: '0.75rem' }}>Juz</div>
                <div style={{ fontFamily: 'var(--font-display)', fontSize: '1.3rem' }}>{n}</div>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}