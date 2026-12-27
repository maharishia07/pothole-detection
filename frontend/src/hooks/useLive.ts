import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { supabase } from '../services/api';

/**
 * Live updates. The database only says "something changed" (its access rules decide who hears it);
 * the pages then ask our API again. While the live line is down, the pages poll instead.
 */
export function useLive(userId: string): boolean {
  const client = useQueryClient();
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = (...keys: string[]) => {
      clearTimeout(timer);
      // A burst of detections becomes one reload.
      timer = setTimeout(() => keys.forEach((key) => void client.invalidateQueries({ queryKey: [key] })), 400);
    };
    const all = () => refresh('complaints', 'analytics', 'notifications');
    const channel = supabase
      .channel(`desk-${userId}`)
      .on('postgres_changes', { event: '*', schema: 'public', table: 'complaints' }, all)
      .on('postgres_changes', { event: 'INSERT', schema: 'public', table: 'notifications', filter: `user_id=eq.${userId}` }, all)
      // Joining the channel is not enough: database changes flow only after this confirmation, seconds later.
      .on('system', {}, ({ extension, status, message }: { extension: string; status: string; message: string }) => {
        if (extension !== 'postgres_changes') return;
        setConnected(status === 'ok');
        if (status === 'ok') all(); // catch up on what was missed until now
        else console.error('Live updates failed:', message);
      })
      .subscribe((state) => {
        if (state !== 'SUBSCRIBED') setConnected(false);
      });
    return () => {
      clearTimeout(timer);
      void supabase.removeChannel(channel);
    };
  }, [client, userId]);

  useEffect(() => {
    if (connected) return;
    const poll = setInterval(() => void client.invalidateQueries(), 20_000);
    return () => clearInterval(poll);
  }, [client, connected]);

  return connected;
}
