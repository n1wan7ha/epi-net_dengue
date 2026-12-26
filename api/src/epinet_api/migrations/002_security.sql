-- Track B demo: who may see and change what, enforced by PostgreSQL itself.
--
-- The API logs in as epinet_api, which can read nothing. In each transaction it switches
-- to demo_anon (no token) or demo_user (a signed token) and sets request.jwt.claims, as
-- Supabase does. Row-level security then reads the claims below. So a bug in the API
-- cannot show one MOH area's reports to another area's officer.

do $$
begin
    if not exists (select from pg_roles where rolname = 'demo_anon') then
        create role demo_anon nologin;
    end if;
    if not exists (select from pg_roles where rolname = 'demo_user') then
        create role demo_user nologin;
    end if;
    if not exists (select from pg_roles where rolname = 'epinet_api') then
        create role epinet_api login noinherit;  -- password set by `epinet-api migrate`
    end if;
end
$$;
grant demo_anon, demo_user to epinet_api;

revoke all on schema demo from public;
grant usage on schema demo to demo_anon, demo_user;

-- Claims -------------------------------------------------------------------------------

create function demo.claim(name text) returns text
language sql stable as $$
    select nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> name
$$;

create function demo.uid() returns uuid
language sql stable as $$ select demo.claim('sub')::uuid $$;

create function demo.app_role() returns text
language sql stable as $$ select coalesce(demo.claim('app_role'), 'anon') $$;

-- True when the caller is staff responsible for this MOH area.
create function demo.covers(area text) returns boolean
language sql stable as $$
    select case demo.app_role()
        when 'admin' then true
        when 'moh_officer' then area = demo.claim('moh_id')
        when 'rdhs' then exists (
            select 1 from demo.moh_areas m
            where m.id = area and m.district_code = demo.claim('district_code'))
        else false
    end
$$;

-- Public reference data ----------------------------------------------------------------

alter table demo.districts enable row level security;
alter table demo.moh_areas enable row level security;
alter table demo.forecasts enable row level security;
grant select on demo.districts, demo.moh_areas, demo.forecasts to demo_anon, demo_user;
create policy everyone_reads on demo.districts for select using (true);
create policy everyone_reads on demo.moh_areas for select using (true);
create policy everyone_reads on demo.forecasts for select using (true);

-- People -------------------------------------------------------------------------------

alter table demo.users enable row level security;
grant select on demo.users to demo_user;
create policy visible_people on demo.users for select to demo_user using (
    id = demo.uid()
    or demo.app_role() = 'admin'
    or (demo.app_role() = 'moh_officer' and moh_id = demo.claim('moh_id'))
    or (demo.app_role() = 'rdhs' and district_code = demo.claim('district_code'))
);

-- Reports and clusters -----------------------------------------------------------------

alter table demo.reports enable row level security;
-- every column but token_hash
grant select (id, public_ref, reporter_id, category, geom, photo, description, client_uuid,
              moh_id, cluster_id, created_at, is_mock_demo)
    on demo.reports to demo_user;
create policy visible_reports on demo.reports for select to demo_user using (
    reporter_id = demo.uid()
    or demo.covers(moh_id)
    or (demo.app_role() = 'phi' and exists (
        select 1 from demo.tasks t
        where t.cluster_id = reports.cluster_id and t.assigned_phi = demo.uid()))
);

alter table demo.clusters enable row level security;
grant select, update (status) on demo.clusters to demo_user;
create policy visible_clusters on demo.clusters for select to demo_user using (
    demo.covers(moh_id)
    or (demo.app_role() = 'phi' and exists (
        select 1 from demo.tasks t where t.cluster_id = clusters.id and t.assigned_phi = demo.uid()))
    or (demo.app_role() = 'citizen' and exists (
        select 1 from demo.reports r where r.cluster_id = clusters.id and r.reporter_id = demo.uid()))
);
create policy officers_change_status on demo.clusters for update to demo_user
    using (demo.app_role() in ('moh_officer', 'admin') and demo.covers(moh_id))
    with check (demo.app_role() in ('moh_officer', 'admin') and demo.covers(moh_id));

-- Tasks and inspections ----------------------------------------------------------------

alter table demo.tasks enable row level security;
grant select, insert on demo.tasks to demo_user;
create policy visible_tasks on demo.tasks for select to demo_user
    using (assigned_phi = demo.uid() or demo.covers(moh_id));
create policy officers_assign on demo.tasks for insert to demo_user with check (
    demo.app_role() in ('moh_officer', 'admin')
    and demo.covers(moh_id)
    and created_by = demo.uid()
    and moh_id = (select c.moh_id from demo.clusters c where c.id = cluster_id)
    and exists (
        select 1 from demo.users u
        where u.id = assigned_phi and u.app_role = 'phi' and u.moh_id = tasks.moh_id)
);

alter table demo.inspections enable row level security;
grant select, insert on demo.inspections to demo_user;
create policy visible_inspections on demo.inspections for select to demo_user using (
    phi_id = demo.uid()
    or exists (select 1 from demo.tasks t where t.id = task_id and demo.covers(t.moh_id))
);
create policy phi_records_own_task on demo.inspections for insert to demo_user with check (
    demo.app_role() = 'phi'
    and phi_id = demo.uid()
    and exists (select 1 from demo.tasks t where t.id = task_id and t.assigned_phi = demo.uid())
);

-- Uploads and the audit log ------------------------------------------------------------

alter table demo.uploads enable row level security;
grant select, insert on demo.uploads to demo_user;
create policy visible_uploads on demo.uploads for select to demo_user
    using (uploaded_by = demo.uid() or demo.app_role() = 'admin');
create policy staff_upload on demo.uploads for insert to demo_user
    with check (demo.app_role() in ('admin', 'moh_officer') and uploaded_by = demo.uid());

alter table demo.audit_log enable row level security;
grant select on demo.audit_log to demo_user;
create policy admin_reads on demo.audit_log for select to demo_user
    using (demo.app_role() = 'admin');

-- Functions that must see more than the caller -----------------------------------------
-- They run as the owner, so each checks the caller's role itself and returns only what
-- that caller may know.

-- Routes a report to the MOH area that covers it (in Sri Lanka's metric grid, EPSG:5234)
-- and joins it to an open cluster of the same kind within 50 m and 7 days.
create function demo.record_report(
    p_category text, p_lng double precision, p_lat double precision, p_token_hash bytea,
    p_client_uuid uuid, p_photo bytea, p_description text, p_reporter uuid, p_at timestamptz
) returns table (public_ref text, cluster_id uuid, moh_id text, duplicate boolean)
language plpgsql security definer set search_path = demo, public as $$
declare
    v_point geometry := st_setsrid(st_makepoint(p_lng, p_lat), 4326);
    v_moh text;
    v_cluster uuid;
    v_ref text;
begin
    select r.public_ref, r.cluster_id, r.moh_id into v_ref, v_cluster, v_moh
    from demo.reports r where r.client_uuid = p_client_uuid;
    if found then
        return query select v_ref, v_cluster, v_moh, true;
        return;
    end if;

    select m.id into v_moh from demo.moh_areas m where st_covers(m.geom, v_point) limit 1;
    if v_moh is not null then
        select r.cluster_id into v_cluster
        from demo.reports r join demo.clusters c on c.id = r.cluster_id
        where c.moh_id = v_moh and c.category = p_category
          and c.status in ('NEW', 'VERIFIED', 'TASKED')
          and r.created_at between p_at - interval '7 days' and p_at
          and st_dwithin(st_transform(r.geom, 5234), st_transform(v_point, 5234), 50)
        order by r.created_at desc
        limit 1;
        if v_cluster is null then
            insert into demo.clusters (moh_id, category, first_reported_at)
            values (v_moh, p_category, p_at) returning id into v_cluster;
        end if;
    end if;

    v_ref := 'RPT-' || to_char(p_at at time zone 'Asia/Colombo', 'YYYYMMDD') || '-'
        || lpad(nextval('demo.report_number')::text, 4, '0');
    insert into demo.reports (public_ref, token_hash, reporter_id, category, geom, photo,
                              description, client_uuid, moh_id, cluster_id, created_at)
    values (v_ref, p_token_hash, p_reporter, p_category, v_point, p_photo, p_description,
            p_client_uuid, v_moh, v_cluster, p_at);
    return query select v_ref, v_cluster, v_moh, false;
end
$$;
revoke all on function demo.record_report from public;

-- What the public may call: always now, and as the caller.
create function demo.submit_report(
    p_category text, p_lng double precision, p_lat double precision, p_token_hash bytea,
    p_client_uuid uuid, p_photo bytea, p_description text
) returns table (public_ref text, cluster_id uuid, moh_id text, duplicate boolean)
language plpgsql security definer set search_path = demo, public as $$
begin
    if demo.app_role() not in ('anon', 'citizen') then
        raise exception 'only members of the public report breeding sites' using errcode = '42501';
    end if;
    return query select * from demo.record_report(
        p_category, p_lng, p_lat, p_token_hash, p_client_uuid, p_photo, p_description,
        case when demo.app_role() = 'citizen' then demo.uid() end, now());
end
$$;
revoke all on function demo.submit_report from public;
grant execute on function demo.submit_report to demo_anon, demo_user;

-- The four stages a reporter sees. A wrong reference or token gives no row, the same as
-- a reference that does not exist, so references cannot be guessed one by one.
create function demo.lookup_report(p_ref text, p_token_hash bytea)
returns table (public_ref text, stage integer, status text, moh_name text,
               cluster_reporters integer, resolution_summary text, updated_at timestamptz)
language plpgsql security definer set search_path = demo, public as $$
begin
    if demo.app_role() not in ('anon', 'citizen') then
        raise exception 'report tracking is for the people who reported' using errcode = '42501';
    end if;
    return query
    select r.public_ref,
           case coalesce(c.status, 'NEW')
               when 'NEW' then 1 when 'VERIFIED' then 2 when 'REJECTED' then 2
               when 'TASKED' then 3 else 4 end,
           case coalesce(c.status, 'NEW')
               when 'NEW' then 'SUBMITTED' when 'VERIFIED' then 'VERIFIED_BY_MOH'
               when 'REJECTED' then 'NOT_ACTIONED' when 'TASKED' then 'ASSIGNED_TO_PHI'
               else 'RESOLVED' end,
           m.name,
           (select count(*)::integer from demo.reports x where x.cluster_id = r.cluster_id),
           (select format('Bti %s g applied; %s of %s wet containers had larvae; cleared',
                          i.larvicide_bti_g, i.positive_containers, i.wet_containers)
            from demo.inspections i where i.task_id = t.id
            order by i.inspected_at desc limit 1),
           greatest(r.created_at, t.created_at,
                    (select max(i.received_at) from demo.inspections i where i.task_id = t.id))
    from demo.reports r
    left join demo.clusters c on c.id = r.cluster_id
    left join demo.moh_areas m on m.id = r.moh_id
    left join demo.tasks t on t.cluster_id = r.cluster_id
    where r.public_ref = p_ref
      and ((p_token_hash is not null and r.token_hash = p_token_hash)
           or (demo.app_role() = 'citizen' and r.reporter_id = demo.uid()));
end
$$;
revoke all on function demo.lookup_report from public;
grant execute on function demo.lookup_report to demo_anon, demo_user;

-- Report counts on a 500 m grid, for everyone, keeping only cells with at least 5
-- reports in the last 28 days, so no single household can be picked out.
create function demo.public_grid_tile(z integer, x integer, y integer) returns bytea
language sql stable security definer set search_path = demo, public as $$
    with bounds as (select st_tileenvelope(z, x, y) as env),
    counted as (
        select floor(st_x(p) / 500) as gx, floor(st_y(p) / 500) as gy, count(*) as reports
        from (select st_transform(geom, 5234) as p from demo.reports
              where created_at > now() - interval '28 days') s
        group by 1, 2
        having count(*) >= 5
    ),
    cells as (
        select st_transform(st_makeenvelope(gx * 500, gy * 500, gx * 500 + 500,
                                            gy * 500 + 500, 5234), 3857) as cell, reports
        from counted
    ),
    mvt as (
        select st_asmvtgeom(cell, env) as geom, reports
        from cells, bounds where st_intersects(cell, env)
    )
    select coalesce((select st_asmvt(mvt.*, 'public_grid_500m') from mvt), ''::bytea)
$$;
revoke all on function demo.public_grid_tile from public;
grant execute on function demo.public_grid_tile to demo_anon, demo_user;

-- An inspection closes its task and the cluster, and is logged.
create function demo.inspection_closes_task() returns trigger
language plpgsql security definer set search_path = demo, public as $$
begin
    update demo.tasks set status = 'DONE' where id = new.task_id;
    update demo.clusters set status = 'RESOLVED'
    where id = (select cluster_id from demo.tasks where id = new.task_id);
    insert into demo.audit_log (actor, action, target)
    values (new.phi_id, 'inspection', new.client_mutation_uuid::text);
    return new;
end
$$;
create trigger inspection_closes_task after insert on demo.inspections
    for each row execute function demo.inspection_closes_task();

create function demo.log_change() returns trigger
language plpgsql security definer set search_path = demo, public as $$
begin
    insert into demo.audit_log (actor, action, target)
    values (demo.uid(), tg_argv[0], tg_argv[1] || ':' || (to_jsonb(new) ->> tg_argv[2]));
    return new;
end
$$;
create trigger task_logged after insert on demo.tasks
    for each row execute function demo.log_change('task', 'cluster', 'cluster_id');
create trigger upload_logged after insert on demo.uploads
    for each row execute function demo.log_change('upload', 'document', 'document_id');

-- Sign-in for mock accounts. The API checks the shared demo password before calling this.
create function demo.demo_account(p_username text)
returns table (id uuid, app_role text, moh_id text, district_code text)
language sql stable security definer set search_path = demo, public as $$
    select u.id, u.app_role, u.moh_id, u.district_code from demo.users u where u.username = p_username
$$;
revoke all on function demo.demo_account from public;
grant execute on function demo.demo_account to demo_anon;
