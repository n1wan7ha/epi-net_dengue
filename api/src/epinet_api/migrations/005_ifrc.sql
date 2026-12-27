-- The IFRC early-action comparison (sEAP2024LK01, MDRLK022): the district trigger line
-- and the forecast's chance of passing it, and the official 2026 counts it is checked on.
-- All public: the same numbers as the public site's data file.

alter table demo.forecasts
    add column ifrc_line numeric,  -- 1.5 times the usual mean, in cases, at least 5
    add column ifrc_chance numeric;

create table demo.official_weeks (
    district_code text not null references demo.districts,
    issued timestamptz not null,  -- the forecast file these came with
    week_end date not null,
    cases integer,  -- NDCU bulletin count; null when the bulletin had none
    ifrc_line numeric,  -- given for the newest week only
    primary key (district_code, issued, week_end)
);

alter table demo.official_weeks enable row level security;
grant select on demo.official_weeks to demo_anon, demo_user;
create policy everyone_reads on demo.official_weeks for select using (true);
