import { useEffect, useRef, useState } from 'react';
import { THEMES, useTheme } from '../context/ThemeContext';

// Round palette button in the top-right corner; opens a small panel of colour themes.
export default function ThemePicker() {
  const { theme, setTheme } = useTheme();
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false);
    }
    function onKey(e) {
      if (e.key === 'Escape') setOpen(false);
    }
    document.addEventListener('pointerdown', onPointerDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('pointerdown', onPointerDown);
      document.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div ref={wrapRef}>
      <button
        className="theme-toggle"
        onClick={() => setOpen((o) => !o)}
        aria-label="Change colour theme"
        aria-expanded={open}
        title="Change colour theme"
      >
        🎨
      </button>

      {open && (
        <div className="theme-panel" role="dialog" aria-label="Colour theme">
          <span className="eyebrow">Colour theme</span>
          <div className="theme-grid">
            {THEMES.map((t) => (
              <button
                key={t.id}
                className={`theme-option${t.id === theme ? ' theme-option--active' : ''}`}
                onClick={() => setTheme(t.id)}
                aria-pressed={t.id === theme}
              >
                <span
                  className="theme-swatch"
                  style={{ background: `linear-gradient(135deg, ${t.ink} 50%, ${t.card} 50%)`, borderColor: t.accent }}
                />
                <span>{t.name}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
