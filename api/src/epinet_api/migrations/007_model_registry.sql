-- The demo's model registry (FR7): one champion, its challengers, and the promotion gate.
-- Scores are real (development period, `epinet model-registry`). Promoting here changes
-- only this registry: the live forecast's model is fixed by the locked analysis plan.

create table demo.model_versions (
    id text primary key,
    position integer not null,  -- order in the file
    name text not null,
    about text not null,
    first_week_end date not null,  -- the scored window
    last_week_end date not null,
    wis double precision not null,  -- mean over h = 1 to 5
    wis_by_h double precision[] not null,
    wis_by_week double precision[] not null,
    coverage_80 double precision not null,
    mae double precision not null
);

-- The newest row names the champion. Nothing is updated, so the history stays whole.
create table demo.model_events (
    id bigint generated always as identity primary key,
    model_id text not null references demo.model_versions,
    previous_id text references demo.model_versions,
    action text not null check (action in ('REGISTERED', 'PROMOTED', 'ROLLED_BACK')),
    note text not null check (length(btrim(note)) between 1 and 500),
    gate jsonb,  -- the checks as they stood when a person signed
    actor uuid references demo.users on delete set null,
    at timestamptz not null default now()
);

alter table demo.model_versions enable row level security;
alter table demo.model_events enable row level security;
grant select on demo.model_versions, demo.model_events to demo_user;
create policy admin_reads on demo.model_versions for select to demo_user
    using (demo.app_role() = 'admin');
create policy admin_reads on demo.model_events for select to demo_user
    using (demo.app_role() = 'admin');

create function demo.champion() returns text
language sql stable security definer set search_path = demo, public as $$
    select e.model_id from demo.model_events e order by e.id desc limit 1
$$;

-- Bulletins that still wait for a person: not read cleanly, and no decision yet.
create function demo.open_bulletins() returns integer
language sql stable security definer set search_path = demo, public as $$
    select count(*)::integer from demo.uploads u
    where u.status <> 'READ'
      and not exists (select 1 from demo.upload_reviews r where r.document_id = u.document_id)
$$;

-- The three automatic checks, one row for each challenger. The fourth is the admin.
create function demo.model_gate()
returns table (model_id text, wis_ok boolean, coverage_ok boolean, data_ok boolean)
language sql stable security definer set search_path = demo, public as $$
    select m.id,
           m.wis <= c.wis and m.last_week_end = c.last_week_end,
           m.coverage_80 between 0.75 and 0.85,
           demo.open_bulletins() = 0
    from demo.model_versions m
    join demo.model_versions c on c.id = demo.champion()
    where m.id <> c.id
$$;

-- The only way to change the champion. p_seen is the champion the admin had on screen.
-- Raises 42501 (not allowed), 23514 (the gate or the rules refuse), 40001 (screen out of date).
create function demo.change_champion(p_model text, p_seen text, p_note text, p_rollback boolean)
returns void
language plpgsql security definer set search_path = demo, public as $$
declare
    v_champion text;
    v_gate jsonb;
begin
    if demo.app_role() is distinct from 'admin' then
        raise exception 'Only an administrator can change the champion.' using errcode = '42501';
    end if;
    perform pg_advisory_xact_lock(hashtext('demo.change_champion'));  -- one at a time
    v_champion := demo.champion();
    if v_champion is distinct from p_seen then
        raise exception 'The champion has changed. Look again.' using errcode = '40001';
    end if;
    if p_model = v_champion then
        raise exception 'This model is already the champion.' using errcode = '23514';
    end if;
    if p_rollback then
        -- Going back must always be possible, so the gate is not asked again.
        if not exists (select 1 from demo.model_events e where e.model_id = p_model) then
            raise exception 'This model has never been the champion.' using errcode = '23514';
        end if;
    else
        select to_jsonb(g) - 'model_id' into v_gate from demo.model_gate() g
        where g.model_id = p_model;
        if v_gate is null then
            raise exception 'No such model.' using errcode = '23514';
        end if;
        if not ((v_gate ->> 'wis_ok')::boolean and (v_gate ->> 'coverage_ok')::boolean
                and (v_gate ->> 'data_ok')::boolean) then
            raise exception 'The gate is not passed.' using errcode = '23514';
        end if;
    end if;
    insert into demo.model_events (model_id, previous_id, action, note, gate, actor)
    values (p_model, v_champion, case when p_rollback then 'ROLLED_BACK' else 'PROMOTED' end,
            p_note, v_gate, demo.uid());
    insert into demo.audit_log (actor, action, target)
    values (demo.uid(), case when p_rollback then 'roll back model' else 'promote model' end,
            'model:' || p_model);
end
$$;

revoke all on function demo.champion, demo.open_bulletins, demo.model_gate,
    demo.change_champion from public;
grant execute on function demo.champion, demo.open_bulletins, demo.model_gate,
    demo.change_champion to demo_user;
