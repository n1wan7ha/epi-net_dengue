-- Track B demo: tables. Everything operational is mock data (is_mock_demo is always true).
-- Forecasts are the real public forecasts, copied from site/latest.json.

create extension if not exists postgis;

create schema if not exists demo;

create table demo.districts (
    code text primary key,  -- HDX code, e.g. LKA.001.001
    name_en text not null,
    geom geometry(MultiPolygon, 4326) not null
);

create table demo.moh_areas (
    id text primary key,
    district_code text not null references demo.districts,
    name text not null,
    geom geometry(MultiPolygon, 4326) not null,
    is_mock_demo boolean not null default true check (is_mock_demo)
);
create index on demo.moh_areas using gist (geom);

create table demo.users (
    id uuid primary key default gen_random_uuid(),
    username text not null unique,
    display_name text not null,
    app_role text not null check (app_role in ('citizen', 'phi', 'moh_officer', 'rdhs', 'admin')),
    moh_id text references demo.moh_areas,
    district_code text references demo.districts,
    is_mock_demo boolean not null default true check (is_mock_demo),
    -- staff below the district level belong to one MOH area, in its district
    check (app_role not in ('phi', 'moh_officer') or (moh_id is not null and district_code is not null)),
    check (app_role <> 'rdhs' or district_code is not null)
);

create table demo.clusters (
    id uuid primary key default gen_random_uuid(),
    moh_id text not null references demo.moh_areas,
    category text not null,
    status text not null default 'NEW'
        check (status in ('NEW', 'VERIFIED', 'TASKED', 'RESOLVED', 'REJECTED')),
    first_reported_at timestamptz not null,
    is_mock_demo boolean not null default true check (is_mock_demo)
);
create index on demo.clusters (moh_id, status);

create sequence demo.report_number;

create table demo.reports (
    id uuid primary key default gen_random_uuid(),
    public_ref text not null unique,
    token_hash bytea not null,  -- SHA-256 of the private token; the token itself is never stored
    reporter_id uuid references demo.users,
    category text not null
        check (category in ('container', 'tyre', 'drain', 'construction', 'other')),
    geom geometry(Point, 4326) not null,
    photo bytea,  -- re-encoded without EXIF
    description text check (length(description) <= 500),
    client_uuid uuid not null unique,
    moh_id text references demo.moh_areas,  -- null when the point is in no MOH area
    cluster_id uuid references demo.clusters,
    created_at timestamptz not null default now(),
    is_mock_demo boolean not null default true check (is_mock_demo)
);
create index on demo.reports using gist (geom);
create index on demo.reports (cluster_id);

create table demo.tasks (
    id uuid primary key default gen_random_uuid(),
    cluster_id uuid not null unique references demo.clusters,
    moh_id text not null references demo.moh_areas,
    assigned_phi uuid not null references demo.users,
    priority text not null check (priority in ('ROUTINE', 'HIGH', 'HIGH_NEAR_SCHOOL')),
    due_at timestamptz not null,
    status text not null default 'ASSIGNED' check (status in ('ASSIGNED', 'DONE')),
    created_by uuid not null references demo.users,
    created_at timestamptz not null default now(),
    is_mock_demo boolean not null default true check (is_mock_demo)
);

create table demo.inspections (
    client_mutation_uuid uuid primary key,  -- made on the phone, so a retry is never a second row
    task_id uuid not null references demo.tasks,
    phi_id uuid not null references demo.users,
    inspected_at timestamptz not null,
    larvicide_bti_g numeric not null default 0 check (larvicide_bti_g >= 0),
    wet_containers integer not null check (wet_containers >= 0),
    positive_containers integer not null
        check (positive_containers >= 0 and positive_containers <= wet_containers),
    action_notes text check (length(action_notes) <= 500),
    received_at timestamptz not null default now(),
    is_mock_demo boolean not null default true check (is_mock_demo)
);

create table demo.uploads (
    document_id uuid primary key default gen_random_uuid(),
    sha256 text not null unique,
    reporting_week text not null check (reporting_week ~ '^\d{4}-W\d{2}$'),
    file_name text not null,
    content bytea not null,
    uploaded_by uuid not null references demo.users,
    status text not null default 'QUEUED' check (status in ('QUEUED', 'READ', 'NEEDS_REVIEW', 'FAILED')),
    created_at timestamptz not null default now(),
    is_mock_demo boolean not null default true check (is_mock_demo)
);

create table demo.forecasts (
    district_code text not null references demo.districts,
    issued timestamptz not null,
    step integer not null,
    week_start date not null,
    week_end date not null,
    cases numeric[] not null check (cardinality(cases) = 7),  -- quantiles 2.5 .. 97.5%
    outbreak_chance numeric,
    usual numeric,
    primary key (district_code, issued, step)
);

create table demo.audit_log (
    id bigint generated always as identity primary key,
    at timestamptz not null default now(),
    actor uuid,
    action text not null,
    target text not null
);
