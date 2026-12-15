import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import VerseText from '../components/VerseText';
import SourcesPanel from '../components/SourcesPanel';

const DESCRIPTIONS = {
  ask: 'Ask a question or type a topic, and see the most relevant Quran verses and hadith, each with its source.',
  exact: 'Search the English translation for an exact word or phrase.',
};

const PLACEHOLDERS = {
  ask: 'e.g. rulings of inheritance, how to be patient…',
  exact: 'e.g. mercy, patience, forgiveness…',
};

export default function Search() {
  const [mode, setMode] = useState('ask'); // 'ask' = verses and hadith for a question, 'exact' = word or phrase
  const [q, setQ] = useState('');
  const [searched, setSearched] = useState('');
  const [found, setFound] = useState(null); // ask: { query, searched_as, sources }
  const [results, setResults] = useState(null); // exact: list of verses
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  function switchMode(next) {
    setMode(next);
    setFound(null);
    setResults(null);
    setError(null);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const text = q.trim();
    const minLength = mode === 'ask' ? 3 : 2;
    if (text.length < minLength) {
      setError(`Type at least ${minLength} characters to search.`);
      return;
    }
    setError(null);
    setLoading(true);
    try {
      if (mode === 'ask') {
        setFound(await api.searchSources(text));
        setResults(null);
      } else {
        setResults(await api.searchVerses(text));
        setFound(null);
      }
      setSearched(text);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <p className="eyebrow">Quran Study Companion</p>
      <h1>Search</h1>
      <p className="muted">{DESCRIPTIONS[mode]}</p>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', margin: '1rem 0' }}>
        {[
          ['ask', 'Ask'],
          ['exact', 'Exact phrase'],
        ].map(([key, label]) => (
          <button
            key={key}
            className={mode === key ? 'btn' : 'btn-secondary'}
            style={{ width: 'auto', padding: '0.5em 1.2em' }}
            onClick={() => switchMode(key)}
          >
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={handleSubmit} style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={PLACEHOLDERS[mode]}
          maxLength={200}
          style={{ flex: 1 }}
        />
        <button className="btn" type="submit" style={{ width: 'auto', padding: '0.75em 1.25em' }}>
          Go
        </button>
      </form>

      {loading && <p className="muted">Searching…</p>}
      {error && <p className="error-text">{error}</p>}

      {found && found.sources.length > 0 && <SourcesPanel data={found} />}

      {found && found.sources.length === 0 && (
        <div className="empty-state">
          {found.note || `Nothing found for "${searched}".`} You can also try the Exact phrase tab.
        </div>
      )}

      {results && results.length > 0 && (
        <p className="muted" style={{ marginBottom: '1rem' }}>
          {results.length} {results.length === 1 ? 'result' : 'results'}
        </p>
      )}

      {results && results.length === 0 && (
        <div className="empty-state">No verses found for "{searched}". Try different words, or switch to Ask.</div>
      )}

      {results?.map((r) => (
        <div key={r.verse.id} className="card" style={{ cursor: 'default' }}>
          <span className="eyebrow">{r.surah_name_english} · Ayah {r.verse.ayah_number}</span>
          <VerseText verse={r.verse} />
          <Link
            to={`/surah/${r.verse.surah_id}?ayah=${r.verse.ayah_number}`}
            className="muted"
            style={{ fontSize: '0.85rem' }}
          >
            Read in context &rarr;
          </Link>
        </div>
      ))}

      {mode === 'ask' && (
        <p className="muted" style={{ fontSize: '0.8rem', marginTop: '1.5rem' }}>
          Results are matched by the words in your question and ranked by relevance. They are shown as they
          appear in the sources, without interpretation, and are not a fatwa. For meaning and context, read
          the tafsir on each surah page or ask a qualified scholar.
        </p>
      )}
    </div>
  );
}
