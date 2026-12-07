-- CommercialElectricPermits.com: commercial electrical, illuminated sign, RTU HVAC,
-- 3-phase subpanel, and commercial Level 2 EV permit plan + AutoCAD (.dwg/.dxf) campaign.
-- Keeps its own queue, stages, drafts, and 4-way angle rotation while sharing
-- opt-outs and contact cooldowns across all campaigns.

begin;

insert into campaigns (key, name, description, sort_order) values (
    'commercial_electric_permits',
    'CommercialElectricPermits.com',
    'Commercial permit plan sets & AutoCAD (.dwg/.dxf) for illuminated signs (NEC 600 / Title 24), RTU HVAC (NEC 440), 3-phase subpanels (NEC 220.87), and commercial EV',
    5
)
on conflict (key) do update set
    name = excluded.name,
    description = excluded.description,
    sort_order = excluded.sort_order,
    active = true;

commit;
