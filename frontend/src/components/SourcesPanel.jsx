import { useState } from 'react';
import { Link } from 'react-router-dom';

/*
  Shows the results of GET /api/v1/sources: the Quran verses and the hadith that best match
  the question, each with its reference, text and a link to read it in context.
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

function SourceCard({ source }) {
  const [open, setOpen] = useState(false);
  const long = source.kind === 'hadith' && source.text_english.length > 350;
  const text = long && !open ? source.text_english.slice(0, 350).replace(/\s+\S*$/, '') + '…' : source.text_english;

  return (
    <div
      className="card"
      style={{ cursor: 'default' }}
    >
      <span className="eyebrow">{source.ref}</span>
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

function Group({ title, items }) {
  if (items.length === 0) return null;
  return (
    <>
      <p className="muted" style={{ margin: '1.2rem 0 0.6rem' }}>
        {title} · {items.length}
      </p>
      {items.map((s) => (
        <SourceCard key={s.id} source={s} />
      ))}
    </>
  );
}

export default function SourcesPanel({ data }) {
  const verses = data.sources.filter((s) => s.kind === 'verse');
  const hadith = data.sources.filter((s) => s.kind === 'hadith');

  return (
    <div>
      {data.searched_as && (
        <p className="muted" style={{ marginBottom: '0.5rem' }}>
          Showing results for <strong>{data.searched_as}</strong>
        </p>
      )}
      <Group title="Quran" items={verses} />
      <Group title="Hadith" items={hadith} />
    </div>
  );
}
