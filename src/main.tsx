import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import { InstallationAuthGate } from './components/InstallationAuthGate';
import App from './App';
import '@fontsource-variable/manrope';
import '@fontsource/ibm-plex-mono/400.css';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <InstallationAuthGate>
        <AppProvider>
          <App />
        </AppProvider>
      </InstallationAuthGate>
    </BrowserRouter>
  </React.StrictMode>,
);
