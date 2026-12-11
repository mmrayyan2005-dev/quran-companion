import { createContext, useContext, useState, useCallback, useEffect } from 'react';

const STORAGE_KEY = 'theme';

// To add a theme: add its colours in global.css (:root[data-theme='...']) and one line here.
// ink / card / accent are only used to draw the little preview circle.
export const THEMES = [
  { id: 'teal', name: 'Teal night', ink: '#0e2429', card: '#15343a', accent: '#c9a24b' },
  { id: 'forest', name: 'Forest green', ink: '#0f2a1c', card: '#173f2a', accent: '#d4b25a' },
  { id: 'sage', name: 'Sage (light)', ink: '#e6eee0', card: '#f6faf1', accent: '#2f6b46' },
  { id: 'midnight', name: 'Midnight blue', ink: '#0d1626', card: '#16233a', accent: '#d8b45f' },
  { id: 'plum', name: 'Plum', ink: '#1d1126', card: '#2c1b3a', accent: '#e0b85c' },
  { id: 'charcoal', name: 'Charcoal', ink: '#131313', card: '#1e1e1e', accent: '#c9a24b' },
  { id: 'sand', name: 'Sand (light)', ink: '#f3ebd6', card: '#fbf6e8', accent: '#8c6a1a' },
];

const DEFAULT_THEME = 'teal';

function loadTheme() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (THEMES.some((t) => t.id === saved)) return saved;
  } catch {
    /* storage unavailable: default theme */
  }
  return DEFAULT_THEME;
}

function applyTheme(id) {
  const root = document.documentElement;
  if (id === DEFAULT_THEME) root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', id);

  // Colour the phone's browser bar / installed-app title bar to match.
  const ink = THEMES.find((t) => t.id === id)?.ink;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta && ink) meta.setAttribute('content', ink);
}

const ThemeContext = createContext(null);

export function ThemeProvider({ children }) {
  const [theme, setThemeState] = useState(loadTheme);

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  const setTheme = useCallback((id) => {
    setThemeState(id);
    try {
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      /* storage unavailable: theme still works for this session */
    }
  }, []);

  return <ThemeContext.Provider value={{ theme, setTheme }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error('useTheme must be used within a ThemeProvider');
  return ctx;
}
