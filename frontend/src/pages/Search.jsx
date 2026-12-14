import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import { useAuth } from '../context/AuthContext';
import VerseText from '../components/VerseText';
import AnswerPanel from '../components/AnswerPanel';

const DESCRIPTIONS = {
  ask: 'Ask a question or type a topic, and get the most relevant verses.',
  answer: 'Ask a question and get a written answer built from Quran verses and hadith, with every source shown.',
  exact: 'Search the English translation for an exact word or phrase.',
};

const PLACEHOLDERS = {
  ask: 'e.g. how to be patient, kindness to parents…',
  answer: 'e.g. rulings of inheritance in Islam',
  exact: 'e.g. mercy, patience, forgiveness…',
};

export default function Search() {
  const { isAuthenticated } = useAuth();
  const [mode, setMode] = useState('ask'); // 'ask' = verses for a question, 'answer' = written answer, 'exact' = word or phrase
  const [q, setQ] = useState('');
  const [searched, setSearched] = useState('');
  const [results, setResults] = useState(null);
  const [written, setWritten] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  function switchMode(next) {
    setMode(next);
    setResults(null);
    setWritten(null);
    setError(null);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    const text = q.trim();
    const minLength = mode === 'answer' ? 5 : mode === 'ask' ? 3 : 2;
    if (text.length < minLength) {
      setError(`Type at least ${minLength} characters to search.`);
      return;
    }
    setError(null);
    setLoading(true);
    try {
      if (mode === 'answer') {
        const data = await api.askWritten(text);
        setSearched(text);
        setWritten(data);
      } else {
        const data = mode === 'ask' ? await api.askVerses(text) : await api.searchVerses(text);
        setSearched(text);
        setResults(data);
      }
    } catch (err) {
      setError(err.status === 401 ? 'Please log in again to use written answers.' : err.message);
    } finally {
      setLoading(false);
    }
  }

  const locked = mode === 'answer' && !isAuthenticated;

  return (
    <div className="page">
      <p className="eyebrow">Quran Study Companion</p>
      <h1>Search</h1>
      <p className="muted">{DESCRIPTIONS[mode]}</p>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', margin: '1rem 0' }}>
        {[
          ['ask', 'Ask'],
          ['answer', 'Answer'],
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

      {locked ? (
        <div className="card" style={{ cursor: 'default' }}>
          <p style={{ margin: '0 0 0.8rem', lineHeight: 1.6 }}>
            Written answers are for logged-in members, to keep them free for everyone. It only takes a minute to sign up
            with your email.
          </p>
          <Link to="/login" className="btn" style={{ display: 'inline-block', width: 'auto', padding: '0.6em 1.4em' }}>
            Log in
          </Link>{' '}
          <Link to="/signup" className="muted">
            or sign up
          </Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit} style={{ display: 'flex', gap: '0.5rem', marginBottom: '1.5rem' }}>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder={PLACEHOLDERS[mode]}
            style={{ flex: 1 }}
          />
          <button className="btn" type="submit" style={{ width: 'auto', padding: '0.75em 1.25em' }}>
            Go
          </button>
        </form>
      )}

      {loading && (
        <p className="muted">
          {mode === 'answer' ? 'Writing your answer… this can take up to 20 seconds.' : 'Searching…'}
        </p>
      )}
      {error && <p className="error-text">{error}</p>}

      {mode === 'answer' && written && <AnswerPanel data={written} />}

      {mode !== 'answer' && results && results.length > 0 && (
        <p className="muted" style={{ marginBottom: '1rem' }}>
          {results.length} {results.length === 1 ? 'result' : 'results'}
          {mode === 'ask' ? ' · best matches first' : ''}
        </p>
      )}

      {mode !== 'answer' && results && results.length === 0 && (
        <div className="empty-state">
          No verses found for "{searched}". Try different words
          {mode === 'exact' ? ', or switch to Ask.' : '.'}
        </div>
      )}

      {mode !== 'answer' &&
        results?.map((r) => (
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
          Ask finds verses by matching the topic words in the English translation. It doesn't interpret
          the verses. For meaning and context, read the tafsir on each surah page or consult a scholar.
        </p>
      )}
      {mode === 'answer' && !written && !loading && (
        <p className="muted" style={{ fontSize: '0.8rem', marginTop: '1.5rem' }}>
          Answers are written by an AI using only the verses and hadith shown with them. They are a study aid, not a
          fatwa. Please check the sources and ask a qualified scholar for personal or detailed rulings.
        </p>
      )}
    </div>
  );
}
