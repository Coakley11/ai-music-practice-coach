-- READ ONLY. Run only after confirming project smpyutzfktjgpdibdbqb.
-- No grants, fixture writes, function calls or schema changes.
begin read only;
select c.relname, pg_get_userbyid(c.relowner) as owner, c.relrowsecurity,
       has_table_privilege('service_role', c.oid, 'SELECT') as service_select,
       has_table_privilege('service_role', c.oid, 'INSERT') as service_insert,
       has_table_privilege('service_role', c.oid, 'UPDATE') as service_update,
       has_table_privilege('service_role', c.oid, 'DELETE') as service_delete
from pg_class c join pg_namespace n on n.oid=c.relnamespace
where n.nspname='public' and c.relname in
 ('music_billing_customers','music_billing_subscriptions',
  'music_billing_webhook_events','music_billing_entitlements')
order by c.relname;
select p.oid::regprocedure as function, pg_get_userbyid(p.proowner) as owner,
       p.prosecdef as security_definer, p.proconfig,
       has_function_privilege('service_role',p.oid,'EXECUTE') as service_execute,
       has_function_privilege('anon',p.oid,'EXECUTE') as anon_execute,
       has_function_privilege('authenticated',p.oid,'EXECUTE') as authenticated_execute,
       pg_get_functiondef(p.oid) as definition
from pg_proc p join pg_namespace n on n.oid=p.pronamespace
where n.nspname='public' and p.proname in
 ('music_billing_attach_customer','music_billing_reserve_checkout',
  'music_billing_claim_delivery','music_billing_complete_delivery','music_billing_fail_delivery')
order by p.proname;
rollback;
