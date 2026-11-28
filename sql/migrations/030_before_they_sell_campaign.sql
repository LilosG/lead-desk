-- Before They Sell (beforetheysell.com): seller-signal territory intelligence,
-- pitched to real estate agents and teams, brokerages, investors and developers.
-- Its own queue, stages, drafts and angle rotation; opt-outs and the 30-day
-- cooldown stay shared with every other campaign.
-- Safe to run twice: it sets the same values again.

begin;

insert into campaigns (key, name, description, sort_order) values (
    'before_they_sell',
    'Before They Sell',
    'Seller signals matched to parcels and ranked weekly, for agents, brokerages, investors and developers',
    4
)
on conflict (key) do update set
    name = excluded.name,
    description = excluded.description,
    sort_order = excluded.sort_order,
    active = true;

commit;
