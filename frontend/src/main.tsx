import '@fontsource-variable/public-sans';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Component, StrictMode, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router';
import App from './App';
import { Toasts } from './components/ui';
import './index.css';
import { ApiError } from './services/api';

const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      // Trying again cannot fix "not allowed" or "not found".
      retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
    },
  },
});

/** Also catches a page chunk that vanished because a new version was deployed. */
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError = () => ({ failed: true });
  render() {
    return this.state.failed ? (
      <main className="p-8">
        <h1 className="mb-3 text-xl font-bold">This page stopped working</h1>
        <button className="btn btn-main" onClick={() => location.reload()}>
          Reload
        </button>
      </main>
    ) : (
      this.props.children
    );
  }
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Boundary>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <Toasts>
            <App />
          </Toasts>
        </BrowserRouter>
      </QueryClientProvider>
    </Boundary>
  </StrictMode>,
);
