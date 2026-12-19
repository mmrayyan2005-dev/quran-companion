import { useRef, useState } from 'react';
import { claimAudio } from './audioManager';

// everyayah.com serves one MP3 per verse, named as 3-digit surah + 3-digit
// ayah (e.g. 001001.mp3 = Surah 1, Ayah 1). No API or ingestion needed —
// we just build the URL directly from numbers already in our data.
// Reciter: Mishary Rashid Alafasy, a widely used, well-recorded reciter.
const RECITER_FOLDER = 'Alafasy_128kbps';

function pad3(n) {
  return String(n).padStart(3, '0');
}

export function getRecitationUrl(surahId, ayahNumber) {
  return `https://everyayah.com/data/${RECITER_FOLDER}/${pad3(surahId)}${pad3(ayahNumber)}.mp3`;
}

export default function AudioButton({ surahId, ayahNumber }) {
  const audioRef = useRef(null);
  const [playing, setPlaying] = useState(false);
  const [paused, setPaused] = useState(false); // stopped part-way, so the next tap resumes
  const [error, setError] = useState(false);

  // called when this audio stops for any reason except finishing (another audio started, or Pause)
  function markStopped() {
    const a = audioRef.current;
    setPlaying(false);
    setPaused(Boolean(a && a.currentTime > 0 && !a.ended));
  }

  function toggle() {
    if (!audioRef.current) {
      audioRef.current = new Audio(getRecitationUrl(surahId, ayahNumber));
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
        if (err && err.name === 'AbortError') return;
        setError(true);
        setPlaying(false);
      });
      setPlaying(true);
      setPaused(false);
    }
  }

  if (error) {
    return <span className="muted" style={{ fontSize: '0.8rem' }}>Audio unavailable</span>;
  }

  return (
    <button
      className="btn-secondary"
      style={{ width: 'auto', padding: '0.3em 0.8em', fontSize: '0.8rem', borderRadius: '999px', whiteSpace: 'nowrap' }}
      onClick={toggle}
      title="Recitation by Mishary Rashid Alafasy"
    >
      {playing ? '⏸ Pause' : paused ? '▶ Resume' : '▶ Listen'}
    </button>
  );
}
