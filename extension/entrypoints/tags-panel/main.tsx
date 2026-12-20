import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import Panel from './Panel';

document.documentElement.classList.toggle('dark', browser.devtools.panels.themeName === 'dark');

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Panel />
  </StrictMode>,
);
