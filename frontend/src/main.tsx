import { StrictMode, useLayoutEffect, useState } from 'react';
import ReactDOM from 'react-dom/client';
import { FluentProvider } from '@fluentui/react-components';
import 'bootstrap-icons/font/bootstrap-icons.css';
import '@fontsource/space-grotesk/400.css';
import '@fontsource/space-grotesk/500.css';
import '@fontsource/space-grotesk/600.css';
import '@fontsource/space-grotesk/700.css';
import App from './App';
import { darkTheme, lightTheme } from './theme';
import './index.css';

type ThemeName = 'dark' | 'light';

function Root() {
  const [theme, setTheme] = useState<ThemeName>(() => {
    const saved = window.localStorage.getItem('chatui-theme');
    return saved === 'light' ? 'light' : 'dark';
  });

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem('chatui-theme', theme);
  }, [theme]);

  return (
    <FluentProvider
      theme={theme === 'dark' ? darkTheme : lightTheme}
      style={{ height: '100vh', width: '100%' }}
    >
      <App theme={theme} onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))} />
    </FluentProvider>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
