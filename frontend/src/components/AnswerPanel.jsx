import { useState } from 'react';
import { Link } from 'react-router-dom';

/*
  Shows a written answer from POST /api/v1/ask:
  the answer text (with tappable citation chips), then the sources it came from.
  When the server could not write an answer it sends a notice and just the sources.
*/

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
    textTransform: 'capitalize',
    verticalAlign: 'middle',
  };
}

const chipStyle = {
  display: 'inline-block',
  margin: '0 0.15rem',
  padding: '0 0.45em',
  fontSize: '0.72rem',
  lineHeight: 1.6,
  borderRadius: '999px',
  border: '1px solid var(--gold)',
  background: 'none',
  color: 'var(--gold-soft)',
  cursor: 'pointer',
  fontFamily: 'var(--font-ui)',
  verticalAlign: 'baseline',
};

// "An-Nisa (4:11)" -> "4:11"; hadith H2 -> "Hadith 2"
function chipLabel(source, id) {
  if (source && source.kind === 'verse') {
    const m = source.ref.match(/\(([^)]+)\)\s*$/);
    if (m) return m[1];
  }
  return id.startsWith('H') ? `Hadith ${id.slice(1)}` : id;
}

// **bold** and [V1] / [H2] chips inside one line of text
function renderInline(text, sourcesById, onCite, keyPrefix) {
  const parts = text.split(/(\*\*[^*]+\*\*|\[[VH]\d+\])/g).filter(Boolean);
  return parts.map((part, i) => {
    const key = `${keyPrefix}-${i}`;
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={key}>{part.slice(2, -2)}</strong>;
    const m = part.match(/^\[([VH]\d+)\]$/);
    if (m) {
      const src = sourcesById[m[1]];
      return (
        <button key={key} type="button" style={chipStyle} title={src ? src.ref : m[1]} onClick={() => onCite(m[1])}>
          {chipLabel(src, m[1])}
        </button>
      );
    }
    return <span key={key}>{part}</span>;
  });
}

// Turns the answer text into paragraphs and bullet lists.
function renderAnswer(answer, sourcesById, onCite) {
  const lines = answer.split(/\n+/).map((l) => l.trim()).filter(Boolean);
  const blocks = [];
  let list = null;
  lines.forEach((line, i) => {
    const item = line.match(/^(?:[*-]|\d+[.)])\s+(.*)$/);
    if (item) {
      if (!list) {
        list = [];
        blocks.push({ type: 'list', items: list, key: i });
      }
      list.push(item[1]);
    } else {
      list = null;
      blocks.push({ type: 'p', text: line, key: i });
    }
  });
  return blocks.map((b) =>
    b.type === 'list' ? (
      <ul key={b.key} style={{ margin: '0.5rem 0', paddingLeft: '1.2rem', lineHeight: 1.7 }}>
        {b.items.map((t, j) => (
          <li key={j} style={{ marginBottom: '0.4rem' }}>
            {renderInline(t, sourcesById, onCite, `${b.key}-${j}`)}
          </li>
        ))}
      </ul>
    ) : (
      <p key={b.key} style={{ margin: '0.6rem 0', lineHeight: 1.7 }}>
        {renderInline(b.text, sourcesById, onCite, `${b.key}`)}
      </p>
    )
  );
}

function SourceCard({ source, flash }) {
  const [open, setOpen] = useState(false);
  const long = source.kind === 'hadith' && source.text_english.length > 350;
  const text = long && !open ? source.text_english.slice(0, 350).replace(/\s+\S*$/, '') + '…' : source.text_english;

  return (
    <div
      id={`src-${source.id}`}
      className="card"
      style={{
        cursor: 'default',
        outline: flash ? '2px solid var(--gold)' : 'none',
        transition: 'outline-color 0.3s',
      }}
    >
      <span className="eyebrow">
        {source.ref}
        {source.cited ? ' · used in the answer' : ''}
      </span>
      {source.grade && (
        <span style={{ ...gradeStyle(source.grade), marginLeft: '0.6rem' }}>{source.grade}</span>
      )}
      {source.kind === 'verse' && source.text_arabic && (
        <p className="arabic-text" dir="rtl" style={{ margin: '0.6rem 0' }}>
          {source.text_arabic}
        </p>
      )}
      <p style={{ margin: '0.6rem 0', lineHeight: 1.6 }}>{text}</p>
      {long && (
        <button
          type="button"
          className="muted"
          onClick={() => setOpen((o) => !o)}
          style={{ background: 'none', border: 'none', padding: 0, marginRight: '1rem', fontSize: '0.85rem', cursor: 'pointer', textDecoration: 'underline' }}
        >
          {open ? 'Show less' : 'Read full hadith'}
        </button>
      )}
      {source.link && (
        <Link to={source.link} className="muted" style={{ fontSize: '0.85rem' }}>
          {source.kind === 'verse' ? 'Read in context' : 'Open collection'} &rarr;
        </Link>
      )}
    </div>
  );
}

export default function AnswerPanel({ data }) {
  const [flashId, setFlashId] = useState(null);
  const sourcesById = Object.fromEntries(data.sources.map((s) => [s.id, s]));
  // sources the answer used come first
  const ordered = [...data.sources].sort((a, b) => Number(b.cited) - Number(a.cited));

  function jumpTo(id) {
    const el = document.getElementById(`src-${id}`);
    if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    setFlashId(id);
    setTimeout(() => setFlashId(null), 1800);
  }

  return (
    <div>
      {data.notice && (
        <div className="card" style={{ cursor: 'default', borderColor: 'var(--gold)' }}>
          <p style={{ margin: 0, lineHeight: 1.6 }}>{data.notice}</p>
        </div>
      )}

      {data.answer && (
        <div className="card" style={{ cursor: 'default' }}>
          <span className="eyebrow">Written answer</span>
          <div>{renderAnswer(data.answer, sourcesById, jumpTo)}</div>
          <p className="muted" style={{ fontSize: '0.8rem', margin: '0.8rem 0 0' }}>
            {data.disclaimer}
          </p>
        </div>
      )}

      {ordered.length > 0 && (
        <>
          <p className="muted" style={{ margin: '1.2rem 0 0.6rem' }}>
            {data.answer ? 'Sources' : 'Sources I found'}
          </p>
          {ordered.map((s) => (
            <SourceCard key={s.id} source={s} flash={flashId === s.id} />
          ))}
        </>
      )}

      <p className="muted" style={{ fontSize: '0.8rem', marginTop: '1.2rem' }}>
        {data.from_cache ? 'This answer was saved from an earlier question, so it did not use your daily limit. ' : ''}
        {data.remaining_today} written {data.remaining_today === 1 ? 'answer' : 'answers'} left today. Your question is sent
        to Google's Gemini to write the answer.
      </p>
    </div>
  );
}
