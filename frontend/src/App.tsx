import { useQuery, useQueryClient } from '@tanstack/react-query';
import { lazy, Suspense, useEffect, useState } from 'react';
import { Link, Navigate, Route, Routes, useLocation } from 'react-router';
import { Empty, Loaded } from './components/ui';
import Shell from './layouts/Shell';
import Login from './pages/Login';
import { api, supabase } from './services/api';
import type { Me } from './types';

const Overview = lazy(() => import('./pages/Overview'));
const MapPage = lazy(() => import('./pages/MapPage'));
const Complaints = lazy(() => import('./pages/Complaints'));
const ComplaintPage = lazy(() => import('./pages/ComplaintPage'));
const Analytics = lazy(() => import('./pages/Analytics'));
const Report = lazy(() => import('./pages/Report'));
const Admin = lazy(() => import('./pages/Admin'));

export default function App() {
  const client = useQueryClient();
  const { pathname } = useLocation();
  const [userId, setUserId] = useState<string | null | undefined>(undefined); // undefined = not known yet

  useEffect(() => {
    const { data } = supabase.auth.onAuthStateChange((_event, session) => setUserId(session?.user.id ?? null));
    return () => data.subscription.unsubscribe();
  }, []);
  // The next person on this computer must not see the last one's data.
  useEffect(() => {
    if (userId === null) client.clear();
  }, [client, userId]);

  if (userId === undefined) return <Empty>Loading…</Empty>;
  if (userId === null) return <Login />;
  if (pathname === '/signup') return <Navigate to="/" replace />; // or signing out would lead back to sign-up
  return <SignedIn userId={userId} />;
}

function SignedIn({ userId }: { userId: string }) {
  const me = useQuery({ queryKey: ['me', userId], queryFn: () => api<Me>('/api/auth/me'), staleTime: 60_000 });
  return (
    <Loaded query={me}>
      {(user) =>
        user.role === 'monitoring_user' ? (
          <main>
            <Suspense fallback={<Empty>Loading…</Empty>}>
              <Report userId={userId} staff={false} />
            </Suspense>
            <footer className="mx-auto max-w-lg p-4">
              <p className="mb-3 text-sm text-quiet">The dashboard is for authority staff. If you work for the municipality, ask your administrator for access.</p>
              <button className="btn" onClick={() => void supabase.auth.signOut()}>
                Sign out
              </button>
            </footer>
          </main>
        ) : (
          <Suspense fallback={<Empty>Loading…</Empty>}>
            <Routes>
              <Route element={<Shell me={user} />}>
                <Route index element={<Overview />} />
                <Route path="map" element={<MapPage />} />
                <Route path="complaints" element={<Complaints />} />
                <Route path="complaints/:id" element={<ComplaintPage me={user} />} />
                <Route path="analytics" element={<Analytics />} />
                <Route path="report" element={<Report userId={userId} staff />} />
                {user.role === 'super_admin' && <Route path="admin" element={<Admin me={user} />} />}
                <Route
                  path="*"
                  element={
                    <Empty>
                      This page does not exist. <Link to="/">Go to the overview</Link>
                    </Empty>
                  }
                />
              </Route>
            </Routes>
          </Suspense>
        )
      }
    </Loaded>
  );
}
