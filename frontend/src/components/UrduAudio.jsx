import { useEffect, useRef, useState } from 'react';
import { claimAudio, releaseAudio } from './audioManager';
import { getRecitationUrl } from './AudioButton';
// Urdu voice: Shamshad Ali Khan reading Fateh Muhammad Jalandhry's translation.
// EveryAyah serves one MP3 per ayah, named as 3-digit surah + 3-digit ayah, the
// same pattern as the Arabic recitation in AudioButton. Nothing is hosted by us:
// if EveryAyah ever changes, only these buttons stop working, not the rest of the app.
const URDU_FOLDER = 'translations/urdu_shamshad_ali_khan_46kbps';

function pad3(n) {
  return String(n).padStart(3, '0');
}

export function getUrduAudioUrl(surahId, ayahNumber) {
  return `https://everyayah.com/data/${URDU_FOLDER}/${pad3(surahId)}${pad3(ayahNumber)}.mp3`;
}

const pillStyle = { width: 'auto', padding: '0.3em 0.8em', fontSize: '0.8rem', borderRadius: '999px', whiteSpace: 'nowrap' };

// A play() call that was cut short by a newer one is normal, not a failure.
function isAbort(err) {
  return Boolean(err && err.name === 'AbortError');
}

// Button for a single ayah.
export function UrduAyahButton({ surahId, ayahNumber }) {
  const audioRef = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [paused, setPaused] = useState(false); // stopped part-way, so the next tap resumes
  const [error, setError] = useState(false);

  useEffect(() => () => {
    if (audioRef.current) {
      audioRef.current.pause();
      releaseAudio(audioRef.current);
    }
  }, []);

  if (error) return <span className="muted" style={{ fontSize: '0.8rem' }}>Urdu audio unavailable</span>;

  function markStopped() {
    const a = audioRef.current;
    setPlaying(false);
    setPaused(Boolean(a && a.currentTime > 0 && !a.ended));
  }

  function toggle() {
    if (!audioRef.current) {
      audioRef.current = new Audio(getUrduAudioUrl(surahId, ayahNumber));
      audioRef.current.addEventListener('ended', () => {
        setPlaying(false);
        setPaused(false);
      });
      audioRef.current.addEventListener('error', () => {
        setError(true);
        setPlaying(false);
      });
    }
    if (playing) {
      audioRef.current.pause();
      markStopped();
    } else {
      claimAudio(audioRef.current, markStopped);
      audioRef.current.play().catch((err) => {
        if (!isAbort(err)) setError(true);
      });
      setPlaying(true);
      setPaused(false);
    }
  }

  return (
    <button
      className="btn-secondary"
      style={pillStyle}
      onClick={toggle}
      title="Urdu translation read by Shamshad Ali Khan"
    >
      {playing ? '⏸ Pause' : paused ? '▶ Resume' : '▶ اردو'}
    </button>
  );
}

//// Plays a playlist built from `verses` (objects with surah_id and ayah_number).
// mode: 'urdu' = Urdu only, 'arabic' = Arabic only, 'both' = Arabic then Urdu for each ayah.
export function UrduPlayAll({ verses, label, mode = 'urdu', showCredit = true }) {
  const audioRef = useRef(null);
  const indexRef = useRef(0);
  const listRef = useRef([]);
  const errorsRef = useRef(0); // clips that failed in a row
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState(0); // 1-based clip being played; 0 = not started
  const [error, setError] = useState(false);

  const sorted = [...verses].sort((a, b) => a.surah_id - b.surah_id || a.ayah_number - b.ayah_number);
  const list = [];
  sorted.forEach((v, i) => {
    if (mode !== 'urdu') list.push({ url: getRecitationUrl(v.surah_id, v.ayah_number), n: i + 1 });
    if (mode !== 'arabic') list.push({ url: getUrduAudioUrl(v.surah_id, v.ayah_number), n: i + 1 });
  });
  listRef.current = list;
  const clipsPerAyah = mode === 'both' ? 2 : 1;

  useEffect(() => () => {
    if (audioRef.current) {
      audioRef.current.pause();
      releaseAudio(audioRef.current);
    }
  }, []);

  function playIndex(i) {
    const audio = audioRef.current;
    const item = listRef.current[i];
    indexRef.current = i;
    setPosition(i + 1);
    audio.src = item.url;
    audio.play().catch((err) => {
      if (isAbort(err)) return; // a newer clip took over: not an error
      setError(true);
      setPlaying(false);
    });
  }

  function ensureAudio() {
    if (!audioRef.current) {
      const audio = new Audio();
      audio.addEventListener('playing', () => {
        errorsRef.current = 0;
      });
      audio.addEventListener('ended', () => {
        const next = indexRef.current + 1;
        if (next < listRef.current.length) {
          playIndex(next);
        } else {
          setPlaying(false);
          setPosition(0);
          indexRef.current = 0;
        }
      });
      audio.addEventListener('error', () => {
        // one missing file should not end the whole surah: skip it, but give up after 3 failures in a row
        errorsRef.current += 1;
        const next = indexRef.current + 1;
        if (errorsRef.current < 3 && next < listRef.current.length) {
          playIndex(next);
        } else {
          setError(true);
          setPlaying(false);
        }
      });
      audioRef.current = audio;
    }
    return audioRef.current;
  }

  function toggle() {
    const audio = ensureAudio();
    if (playing) {
      audio.pause();
      setPlaying(false);
      return;
    }
    claimAudio(audio, () => setPlaying(false));
    setPlaying(true);
    if (position > 0) {
      audio.play().catch((err) => {
        if (!isAbort(err)) setError(true); // resume where it paused
      });
    } else {
      playIndex(0);
    }
  }

  // jump to the start of the previous / next ayah
  function jumpAyah(delta) {
    const audio = ensureAudio();
    const currentAyah = Math.floor(indexRef.current / clipsPerAyah);
    const target = Math.min(sorted.length - 1, Math.max(0, currentAyah + delta));
    claimAudio(audio, () => setPlaying(false));
    setPlaying(true);
    playIndex(target * clipsPerAyah);
  }

  function stop() {
    if (audioRef.current) audioRef.current.pause();
    indexRef.current = 0;
    errorsRef.current = 0;
    setPosition(0);
    setPlaying(false);
  }

  if (list.length === 0) return null;
  if (error) return <p className="muted" style={{ fontSize: '0.85rem' }}>Audio unavailable right now.</p>;

  const current = position > 0 ? listRef.current[position - 1] : null;
  const currentAyahNumber = current ? current.n : 0;

  return (
    <div style={{ margin: '0.5rem 0 1rem' }}>
      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', flexWrap: 'wrap' }}>
        <button className="btn" style={{ width: 'auto', padding: '0.45em 1.1em', fontSize: '0.9rem' }} onClick={toggle}>
          {playing ? '⏸ Pause' : position > 0 ? '▶ Resume' : `▶ ${label}`}
        </button>
        {position > 0 && (
          <>
            <button className="btn-secondary" style={pillStyle} onClick={() => jumpAyah(-1)} aria-label="Previous ayah">
              ⏮ Prev
            </button>
            <button
              className="btn-secondary"
              style={pillStyle}
              onClick={() => jumpAyah(1)}
              disabled={currentAyahNumber >= sorted.length}
              aria-label="Next ayah"
            >
              Next ⏭
            </button>
            <button className="btn-secondary" style={pillStyle} onClick={stop}>■ Stop</button>
            <span className="muted" style={{ fontSize: '0.85rem' }}>
              Ayah {currentAyahNumber} of {sorted.length}
            </span>
          </>
        )}
      </div>
      {showCredit && (
        <p className="muted" style={{ fontSize: '0.75rem', marginTop: '0.4rem' }}>
          Urdu voice: Shamshad Ali Khan, reading Fateh Muhammad Jalandhry's translation.
        </p>
      )}
    </div>
  );
}
