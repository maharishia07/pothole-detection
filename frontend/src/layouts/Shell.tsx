import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, NavLink, Outlet } from 'react-router';
import { Empty, Loaded } from '../components/ui';
import { useLive } from '../hooks/useLive';
import { api, supabase } from '../services/api';
import { ago } from '../services/format';
import type { Me, Notification } from '../types';

export default function Shell({ me }: { me: Me }) {
  const live = useLive(me.id);
  const pages: [string, string][] = [
    ['/', 'Overview'],
    ['/map', 'Map'],
    ['/complaints', 'Complaints'],
    ['/analytics', 'Analytics'],
    ['/report', 'Report'],
    ...(me.role === 'super_admin' ? [['/admin', 'People'] as [string, string]] : []),
  ];
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:bg-white focus:p-2">
        Skip to content
      </a>
      <header className="sticky top-0 z-[1000] flex flex-wrap items-center gap-x-5 border-b-4 border-lane bg-asphalt px-4 text-white">
        <Link to="/" className="py-3 text-lg font-extrabold">
          Road Desk
        </Link>
        <nav aria-label="Main" className="order-last -mx-4 flex w-screen overflow-x-auto px-2 md:order-none md:mx-0 md:w-auto md:px-0">
          {pages.map(([to, name]) => (
            <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `px-3 py-3 text-sm font-semibold ${isActive ? 'bg-white/15' : 'text-white/80 hover:text-white'}`}>
              {name}
            </NavLink>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-3 text-sm">
          <span role="status" className="flex items-center gap-1.5">
            <span aria-hidden className={`size-2 rounded-full ${live ? 'bg-emerald-400' : 'bg-lane'}`} />
            {live ? 'Live' : 'Reconnecting'}
          </span>
          <Bell />
          <button className="cursor-pointer py-2 font-semibold underline-offset-4 hover:underline" onClick={() => void supabase.auth.signOut()}>
            Sign out
          </button>
        </div>
      </header>
      <main id="main" className="flex flex-1 flex-col">
        <Outlet />
      </main>
    </div>
  );
}

function Bell() {
  const [open, setOpen] = useState(false);
  const client = useQueryClient();
  const query = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ items: Notification[]; unread: number }>('/api/notifications') });
  const read = useMutation({
    mutationFn: (id: string | null) =>
      id ? api(`/api/notifications/${id}/read`, { method: 'PATCH' }) : api('/api/notifications/read-all', { method: 'POST' }),
    onSettled: () => client.invalidateQueries({ queryKey: ['notifications'] }),
  });
  const unread = query.data?.unread ?? 0;
  return (
    <div className="relative" onKeyDown={(e) => e.key === 'Escape' && setOpen(false)}>
      <button aria-expanded={open} className="cursor-pointer rounded px-2 py-2 font-semibold hover:bg-white/15" onClick={() => setOpen(!open)}>
        Alerts{unread > 0 && <span className="ml-1.5 rounded-full bg-lane px-1.5 py-0.5 text-xs font-bold text-ink">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="panel absolute right-0 mt-1 max-h-[70vh] w-[min(22rem,90vw)] overflow-y-auto text-ink shadow-xl">
          <div className="flex items-center justify-between border-b border-line p-3">
            <h2 className="font-bold">Alerts</h2>
            {unread > 0 && (
              <button className="btn" onClick={() => read.mutate(null)}>
                Mark all read
              </button>
            )}
          </div>
          <Loaded query={query}>
            {(data) =>
              data.items.length ? (
                <ul>
                  {data.items.map((n) => (
                    <li key={n.id} className={`border-b border-line last:border-0 ${n.is_read ? '' : 'bg-lane/15'}`}>
                      <Link
                        className="block p-3 text-sm hover:bg-concrete"
                        to={n.complaint_id ? `/complaints/${n.complaint_id}` : '/'}
                        onClick={() => {
                          if (!n.is_read) read.mutate(n.id);
                          setOpen(false);
                        }}
                      >
                        {n.message}
                        <span className="block text-xs text-quiet">{ago(n.created_at)}</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>No alerts yet.</Empty>
              )
            }
          </Loaded>
        </div>
      )}
    </div>
  );
}
