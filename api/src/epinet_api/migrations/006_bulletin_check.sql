-- The bulletin check (FR7): what was read from each uploaded PDF, and what a person decided.
-- Numbers are kept as printed and are never edited; a doubtful one is flagged beside it
-- (decision 0002).

alter table demo.uploads
    add column read_method text check (read_method in ('text', 'ocr')),
    add column read_week_end date,  -- the Sunday in the bulletin's own heading
    add column printed_totals integer[],  -- the Total row, one for each column; null if unreadable
    add column notes text[] not null default '{}';  -- why a person should look

create table demo.upload_values (
    document_id uuid not null references demo.uploads on delete cascade,
    unit text not null,  -- one of the bulletin's 26 rows
    position smallint not null check (position between 0 and 5),  -- column, left to right
    measure text not null check (measure in ('weekly', 'cumulative')),
    week_end date not null,
    cases integer not null check (cases >= 0),
    starred boolean not null,  -- the source marks values it has revised
    check_result text not null check (check_result in ('ok', 'mismatch', 'unchecked')),
    primary key (document_id, unit, position)
);

-- Every decision is a new row, so an earlier one is never lost. The newest counts.
create table demo.upload_reviews (
    id bigint generated always as identity primary key,
    document_id uuid not null references demo.uploads on delete cascade,
    decision text not null check (decision in ('APPROVED', 'FLAGGED')),
    note text not null default '' check (length(note) <= 500),
    flags jsonb not null default '[]',  -- [{"unit": "Galle", "position": 3}]
    reviewed_by uuid not null references demo.users on delete cascade,
    reviewed_at timestamptz not null default now(),
    check (decision = 'FLAGGED' or flags = '[]'),
    check (decision = 'APPROVED' or length(btrim(note)) > 0)
);
create index on demo.upload_reviews (document_id);

-- No update or delete is granted on either table.
alter table demo.upload_values enable row level security;
grant select, insert on demo.upload_values to demo_user;
create policy with_the_upload on demo.upload_values for select to demo_user
    using (exists (select 1 from demo.uploads u where u.document_id = upload_values.document_id));
create policy when_uploaded on demo.upload_values for insert to demo_user
    with check (exists (
        select 1 from demo.uploads u
        where u.document_id = upload_values.document_id
          and u.uploaded_by = demo.uid()
          and u.created_at = now()  -- the same transaction as the upload, never later
    ));

alter table demo.upload_reviews enable row level security;
grant select, insert on demo.upload_reviews to demo_user;
create policy with_the_upload on demo.upload_reviews for select to demo_user
    using (exists (select 1 from demo.uploads u where u.document_id = upload_reviews.document_id));
create policy admin_decides on demo.upload_reviews for insert to demo_user
    with check (demo.app_role() = 'admin' and reviewed_by = demo.uid());

create trigger approval_logged after insert on demo.upload_reviews
    for each row when (new.decision = 'APPROVED')
    execute function demo.log_change('approve bulletin', 'document', 'document_id');
create trigger flag_logged after insert on demo.upload_reviews
    for each row when (new.decision = 'FLAGGED')
    execute function demo.log_change('flag bulletin', 'document', 'document_id');
