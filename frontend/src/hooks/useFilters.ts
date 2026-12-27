import { useSearchParams } from 'react-router';
import { dayEnd, dayStart } from '../services/format';

/** Filters live in the address bar, so a filtered view can be shared, reloaded and gone back to. */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const get = (key: string) => params.get(key);
  const set = (key: string, value: string | string[] | null) =>
    setParams(
      (old) => {
        const next = new URLSearchParams(old);
        next.delete(key);
        for (const v of Array.isArray(value) ? value : [value]) if (v) next.append(key, v);
        if (key !== 'page') next.delete('page');
        return next;
      },
      { replace: true },
    );
  return {
    get,
    set,
    clear: () => setParams({}, { replace: true }),
    active: [...params.keys()].some((key) => key !== 'page' && key !== 'sort'),
    query: {
      search: get('search'),
      status: params.getAll('status'),
      severity: params.getAll('severity'),
      area: get('area'),
      department_id: get('department'),
      from_date: dayStart(get('from')),
      to_date: dayEnd(get('to')),
    },
  };
}
