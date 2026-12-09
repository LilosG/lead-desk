-- Website Preview ($99/mo): live v4 concept websites on preview.lilosgrowth.com
-- with 2-tier Square self-serve checkout ($99/mo Launch, $199/mo Growth).

begin;

insert into campaigns (key, name, description, sort_order) values (
    'website_preview',
    'Website Preview ($99/mo)',
    'Auto-published live v4 concept website on preview.lilosgrowth.com with $99/mo & $199/mo Square WaaS checkout',
    7
)
on conflict (key) do update set
    name = excluded.name,
    description = excluded.description,
    sort_order = excluded.sort_order,
    active = true;

commit;
