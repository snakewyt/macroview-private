import { useLayoutEffect, useState } from 'react';
import Dashboard from './components/Dashboard';
import { ThemeContext } from './ThemeContext';

function App() {
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem('macroview-theme') === 'light' ? 'light' : 'dark'; }
    catch { return 'dark'; }
  });

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem('macroview-theme', theme); }
    catch { /* Still allow switching without browser storage. */ }
  }, [theme]);

  return (
    <ThemeContext.Provider value={{ theme, toggleTheme: () => setTheme(t => t === 'dark' ? 'light' : 'dark') }}>
      <Dashboard />
    </ThemeContext.Provider>
  );
}

export default App;
