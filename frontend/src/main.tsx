import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from '@/App';
import { applyThemeToDocument, useThemeStore } from '@/stores/themeStore';
import '@/styles/index.css';

applyThemeToDocument(useThemeStore.getState().theme);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
