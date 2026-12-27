-- Track B demo tools: the school flag and the repeated-photo check.
--
-- School flag: a cluster whose report falls within 200 m of a school (OpenStreetMap,
-- api/mock/schools.geojson) keeps that school's name, and a task made from it is
-- HIGH_NEAR_SCHOOL unless the officer chooses otherwise.
--
-- Repeated photo: reports keep a 64-bit perceptual hash of their (cleaned) photo. A report
-- that matches all four signals of the Contextual Report (within 50 m, within 7 days, same
-- kind, photo similarity at least 0.85, that is at most 9 of 64 bits different) is marked
-- as a copy of the earlier one. It still joins the cluster, but is not counted as another
-- person seeing the site. Different photos of the same place are not copies.

create table demo.schools (
    osm text primary key,  -- node/123, way/456: the OpenStreetMap object
    name text not null default '',
    geom geometry(Point, 5234) not null  -- metres, like every distance check here
);
create index on demo.schools using gist (geom);

alter table demo.schools enable row level security;
grant select on demo.schools to demo_anon, demo_user;
create policy everyone_reads on demo.schools for select using (true);

alter table demo.clusters add column near_school text;  -- the school's name, '' if unnamed
alter table demo.reports add column photo_hash bigint;
alter table demo.reports add column duplicate_of uuid references demo.reports;
grant select (photo_hash, duplicate_of) on demo.reports to demo_user;

-- How alike two photo hashes are: 1 is the same picture, about 0.5 is unrelated.
create function demo.photo_similarity(a bigint, b bigint) returns double precision
language sql immutable parallel safe as $$
    select 1 - bit_count((a # b)::bit(64))::double precision / 64
$$;

drop function demo.submit_report(text, double precision, double precision, bytea, uuid, bytea, text);
drop function demo.record_report(text, double precision, double precision, bytea, uuid, bytea,
                                 text, uuid, timestamptz);

create function demo.record_report(
    p_category text, p_lng double precision, p_lat double precision, p_token_hash bytea,
    p_client_uuid uuid, p_photo bytea, p_photo_hash bigint, p_description text,
    p_reporter uuid, p_at timestamptz
) returns table (public_ref text, cluster_id uuid, moh_id text, duplicate boolean)
language plpgsql security definer set search_path = demo, public as $$
declare
    v_point geometry := st_setsrid(st_makepoint(p_lng, p_lat), 4326);
    v_metres geometry := st_transform(st_setsrid(st_makepoint(p_lng, p_lat), 4326), 5234);
    v_moh text;
    v_cluster uuid;
    v_copy_of uuid;
    v_school text;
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
          and st_dwithin(st_transform(r.geom, 5234), v_metres, 50)
        order by r.created_at desc
        limit 1;
        if v_cluster is null then
            insert into demo.clusters (moh_id, category, first_reported_at)
            values (v_moh, p_category, p_at) returning id into v_cluster;
        end if;

        if p_photo_hash is not null then
            select coalesce(r.duplicate_of, r.id) into v_copy_of
            from demo.reports r
            where r.cluster_id = v_cluster and r.photo_hash is not null
              and r.created_at between p_at - interval '7 days' and p_at
              and st_dwithin(st_transform(r.geom, 5234), v_metres, 50)
              and demo.photo_similarity(r.photo_hash, p_photo_hash) >= 0.85
            order by demo.photo_similarity(r.photo_hash, p_photo_hash) desc, r.created_at
            limit 1;
        end if;

        select s.name into v_school from demo.schools s
        where st_dwithin(s.geom, v_metres, 200)
        order by s.geom <-> v_metres
        limit 1;
        if found then
            update demo.clusters c set near_school = v_school
            where c.id = v_cluster and c.near_school is null;
        end if;
    end if;

    v_ref := 'RPT-' || to_char(p_at at time zone 'Asia/Colombo', 'YYYYMMDD') || '-'
        || lpad(nextval('demo.report_number')::text, 4, '0');
    insert into demo.reports (public_ref, token_hash, reporter_id, category, geom, photo,
                              photo_hash, duplicate_of, description, client_uuid, moh_id,
                              cluster_id, created_at)
    values (v_ref, p_token_hash, p_reporter, p_category, v_point, p_photo, p_photo_hash,
            v_copy_of, p_description, p_client_uuid, v_moh, v_cluster, p_at);
    return query select v_ref, v_cluster, v_moh, false;
end
$$;
revoke all on function demo.record_report from public;

create function demo.submit_report(
    p_category text, p_lng double precision, p_lat double precision, p_token_hash bytea,
    p_client_uuid uuid, p_photo bytea, p_photo_hash bigint, p_description text
) returns table (public_ref text, cluster_id uuid, moh_id text, duplicate boolean)
language plpgsql security definer set search_path = demo, public as $$
begin
    if demo.app_role() not in ('anon', 'citizen') then
        raise exception 'only members of the public report breeding sites' using errcode = '42501';
    end if;
    return query select * from demo.record_report(
        p_category, p_lng, p_lat, p_token_hash, p_client_uuid, p_photo, p_photo_hash,
        p_description, case when demo.app_role() = 'citizen' then demo.uid() end, now());
end
$$;
revoke all on function demo.submit_report from public;
grant execute on function demo.submit_report to demo_anon, demo_user;

-- The reporter sees how many people reported the site: copies of a photo are not counted.
create or replace function demo.lookup_report(p_ref text, p_token_hash bytea)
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
           (select count(*)::integer from demo.reports x
            where x.cluster_id = r.cluster_id and x.duplicate_of is null),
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
