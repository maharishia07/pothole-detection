import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { useDepartments } from '../components/FilterBar';
import { Empty, Loaded, useToast } from '../components/ui';
import { api } from '../services/api';
import type { Me, Page, Person, Role } from '../types';

const ROLES: Record<Role, string> = {
  super_admin: 'Super admin',
  municipal_authority: 'Municipal authority',
  department_officer: 'Department officer',
  monitoring_user: 'Monitoring user',
};
const SIZE = 50;

export default function Admin({ me }: { me: Me }) {
  const client = useQueryClient();
  const say = useToast();
  const departments = useDepartments();
  const [page, setPage] = useState(0);
  const people = useQuery({
    queryKey: ['people', page],
    queryFn: () => api<Page<Person>>('/api/users', { query: { limit: SIZE, offset: page * SIZE } }),
  });
  const add = useMutation({
    mutationFn: (body: object) => api('/api/departments', { method: 'POST', body }),
    onSuccess: () => {
      say('Department added.');
      void client.invalidateQueries({ queryKey: ['departments'] });
    },
    onError: (e) => say(e.message, 'error'),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries([...new FormData(form)].filter(([, v]) => String(v).trim()));
    add.mutate(data, { onSuccess: () => form.reset() });
  }

  return (
    <div className="mx-auto grid w-full max-w-6xl content-start gap-5 p-4">
      <h1 className="text-2xl font-extrabold">People and departments</h1>
      <section aria-label="Departments" className="panel p-4">
        <h2 className="mb-3 font-bold">Departments</h2>
        <Loaded query={departments}>
          {({ items }) =>
            items.length ? (
              <ul className="mb-4 text-sm">
                {items.map((d) => (
                  <li key={d.id} className="border-b border-line py-2">
                    <strong>{d.department_name}</strong> <span className="text-quiet">{[d.area, d.contact_information].filter(Boolean).join(', ')}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <Empty>Add a department so complaints can be assigned.</Empty>
            )
          }
        </Loaded>
        <form onSubmit={submit} className="grid items-end gap-3 sm:grid-cols-[1fr_1fr_1fr_auto]">
          <label className="text-sm font-semibold">
            Name
            <input name="department_name" required maxLength={120} className="field mt-1" />
          </label>
          <label className="text-sm font-semibold">
            Area
            <input name="area" maxLength={120} className="field mt-1" />
          </label>
          <label className="text-sm font-semibold">
            Contact
            <input name="contact_information" maxLength={300} className="field mt-1" />
          </label>
          <button className="btn btn-main" disabled={add.isPending}>
            Add department
          </button>
        </form>
      </section>
      <section aria-label="People" className="panel p-4">
        <h2 className="mb-3 font-bold">People</h2>
        <Loaded query={people}>
          {({ items, total }) => (
            <>
              <ul>
                {items.map((p) => (
                  <Row key={`${p.id}${p.role}${p.department_id}${p.is_active}`} person={p} self={p.id === me.id} />
                ))}
              </ul>
              {total > SIZE && (
                <div className="mt-3 flex justify-between">
                  <button className="btn" disabled={page === 0} onClick={() => setPage(page - 1)}>
                    Previous
                  </button>
                  <button className="btn" disabled={(page + 1) * SIZE >= total} onClick={() => setPage(page + 1)}>
                    Next
                  </button>
                </div>
              )}
            </>
          )}
        </Loaded>
      </section>
    </div>
  );
}

function Row({ person, self }: { person: Person; self: boolean }) {
  const client = useQueryClient();
  const say = useToast();
  const departments = useDepartments();
  const [role, setRole] = useState(person.role);
  const [department, setDepartment] = useState(person.department_id ?? '');
  const [active, setActive] = useState(person.is_active);
  const officer = role === 'department_officer';
  const changed = role !== person.role || active !== person.is_active || (officer && department !== (person.department_id ?? ''));
  const save = useMutation({
    mutationFn: () => api(`/api/users/${person.id}`, { method: 'PATCH', body: { role, department_id: officer ? department : null, is_active: active } }),
    onSuccess: () => {
      say('Access changed.');
      void client.invalidateQueries({ queryKey: ['people'] });
    },
    onError: (e) => say(e.message, 'error'),
  });
  return (
    <li className="grid items-center gap-3 border-b border-line py-3 text-sm last:border-0 md:grid-cols-[1.5fr_1fr_1fr_auto_auto]">
      <span className="min-w-0 truncate">
        <strong>{person.name || 'No name'}</strong> <span className="text-quiet">{person.email}</span>
      </span>
      <select aria-label={`Role of ${person.email}`} className="field" disabled={self} value={role} onChange={(e) => setRole(e.target.value as Role)}>
        {Object.entries(ROLES).map(([value, name]) => (
          <option key={value} value={value}>
            {name}
          </option>
        ))}
      </select>
      <select
        aria-label={`Department of ${person.email}`}
        className="field"
        disabled={self || !officer}
        value={officer ? department : ''}
        onChange={(e) => setDepartment(e.target.value)}
      >
        <option value="">{officer ? 'Choose a department' : 'None'}</option>
        {departments.data?.items.map((d) => (
          <option key={d.id} value={d.id}>
            {d.department_name}
          </option>
        ))}
      </select>
      <label className="flex items-center gap-2">
        <input type="checkbox" disabled={self} checked={active} onChange={(e) => setActive(e.target.checked)} /> Active
      </label>
      {self ? (
        <span className="text-quiet">You</span>
      ) : (
        <button className="btn" disabled={!changed || save.isPending || (officer && !department)} onClick={() => save.mutate()}>
          Save
        </button>
      )}
    </li>
  );
}
