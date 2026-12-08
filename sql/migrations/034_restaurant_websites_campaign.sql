-- Restaurant Websites & GBP: decoupled fast custom front-ends + active GBP management
-- for established restaurants on POS/platform website builders (Toast, Popmenu, BentoBox,
-- SpotHopper, Owner.com, Square Online) with zero backend/POS operational changes.

begin;

insert into campaigns (key, name, description, sort_order) values (
    'restaurant_websites',
    'Restaurant Websites & GBP',
    'Decoupled custom front-end websites + active GBP management for restaurants on POS/platform builders (zero backend/POS changes)',
    6
)
on conflict (key) do update set
    name = excluded.name,
    description = excluded.description,
    sort_order = excluded.sort_order,
    active = true;

commit;
