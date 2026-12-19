import { Fragment, useEffect, useMemo, useState } from 'react';
import { claimAudio } from './audioManager';
import { loadWordTable, splitWords, useWordTap, wordAudioUrl } from '../wordAudio';

// The Arabic text of one ayah. When word audio is available for it, every word is
// tappable and plays that word. Otherwise it is the same plain paragraph as before.
export default function ArabicText({ verse, text }) {
  const enabled = useWordTap();
  const [files, setFiles] = useState(null); // real audio file number of each word
  const [active, setActive] = useState(-1); // word being played
  const [failed, setFailed] = useState(false);
  const words = useMemo(() => splitWords(text), [text]);

  useEffect(() => {
    if (!enabled) return undefined;
    let cancelled = false;
    loadWordTable(verse.surah_id).then((table) => {
      if (!cancelled) setFiles((table && table[verse.ayah_number - 1]) || null);
    });
    return () => {
      cancelled = true;
    };
  }, [enabled, verse.surah_id, verse.ayah_number]);

  const usable = enabled && files && files.length === words.length;
  if (!usable) return <p className="arabic-text">{text}</p>;

  function play(i, e) {
    e.preventDefault();
    e.stopPropagation(); // never also open a link the verse might sit inside
    const file = files[i];
    if (!file) return; // the one word in the Quran with no recording
    const audio = new Audio(wordAudioUrl(verse.surah_id, verse.ayah_number, file));
    audio.addEventListener('ended', () => setActive(-1));
    audio.addEventListener('error', () => {
      setActive(-1);
      setFailed(true);
      setTimeout(() => setFailed(false), 3000);
    });
    claimAudio(audio, () => setActive(-1)); // stops any other recitation first
    setActive(i);
    audio.play().catch((err) => {
      if (err && err.name === 'AbortError') return;
      setActive(-1);
    });
  }

  return (
    <>
      <p className="arabic-text">
        {words.map((w, i) => (
          <Fragment key={i}>
            <span
              role="button"
              tabIndex={0}
              className={i === active ? 'word-tap is-playing' : 'word-tap'}
              onClick={(e) => play(i, e)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') play(i, e);
              }}
            >
              {w}
            </span>
            {i < words.length - 1 ? ' ' : ''}
          </Fragment>
        ))}
      </p>
      {failed && (
        <p className="muted" style={{ fontSize: '0.8rem', margin: '-0.4rem 0 0.6rem' }}>
          Word audio couldn't load. Check your connection.
        </p>
      )}
    </>
  );
}
