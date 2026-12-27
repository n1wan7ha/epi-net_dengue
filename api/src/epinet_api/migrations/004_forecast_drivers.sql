-- What pushed each real forecast up or down (SHAP parts by input group), from
-- site/drivers.json on the live-forecasts branch (`epinet drivers`). Public, like the
-- forecasts. Parts are on the forecast's log scale: +0.1 is about 10% higher.

create table demo.forecast_drivers (
    district_code text not null,
    issued timestamptz not null,
    step integer not null,
    expected double precision not null,  -- the average predicted change (all forecasts)
    predicted double precision not null,  -- this forecast's change: expected + all parts
    groups jsonb not null,  -- {"own cases": -0.15, "rain (ERA5-Land)": 0.06, ...}
    filled text[] not null default '{}',  -- groups with an input not yet published
    primary key (district_code, issued, step),
    foreign key (district_code, issued, step)
        references demo.forecasts (district_code, issued, step) on delete cascade
);

alter table demo.forecast_drivers enable row level security;
grant select on demo.forecast_drivers to demo_anon, demo_user;
create policy everyone_reads on demo.forecast_drivers for select using (true);
