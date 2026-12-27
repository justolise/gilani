-- Catalog-only snapshot for reconciliation against the portable Alembic baseline.
-- Run through scripts/capture-schema-snapshot.sh using a read-only database role.
BEGIN READ ONLY;

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'schemas',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'owner', r.rolname
  ) ORDER BY n.nspname), '[]'::jsonb)
))
FROM pg_namespace n
JOIN pg_roles r ON r.oid = n.nspowner
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%'
  AND n.nspname NOT LIKE 'pg_temp_%'
  AND n.nspname NOT LIKE 'pg_toast_temp_%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'extensions',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'name', e.extname, 'version', e.extversion, 'schema', n.nspname
  ) ORDER BY e.extname), '[]'::jsonb)
))
FROM pg_extension e
JOIN pg_namespace n ON n.oid = e.extnamespace;

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'roles',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'name', rolname, 'superuser', rolsuper, 'inherit', rolinherit,
    'create_role', rolcreaterole, 'create_db', rolcreatedb,
    'can_login', rolcanlogin, 'replication', rolreplication,
    'bypass_rls', rolbypassrls
  ) ORDER BY rolname), '[]'::jsonb)
))
FROM pg_roles;


SELECT jsonb_pretty(jsonb_build_object(
  'section', 'role_memberships',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'role', parent.rolname, 'member', member.rolname,
    'grantor', pg_get_userbyid(m.grantor), 'admin_option', m.admin_option
  ) ORDER BY parent.rolname, member.rolname), '[]'::jsonb)
))
FROM pg_auth_members m
JOIN pg_roles parent ON parent.oid = m.roleid
JOIN pg_roles member ON member.oid = m.member;

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'default_privileges',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'owner_role', pg_get_userbyid(d.defaclrole),
    'schema', n.nspname,
    'object_type', d.defaclobjtype,
    'grantee', CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
    'grantor', pg_get_userbyid(x.grantor),
    'privilege', x.privilege_type,
    'grantable', x.is_grantable
  ) ORDER BY n.nspname, pg_get_userbyid(d.defaclrole), d.defaclobjtype, CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END, x.privilege_type), '[]'::jsonb)
))
FROM pg_default_acl d
LEFT JOIN pg_namespace n ON n.oid = d.defaclnamespace
CROSS JOIN LATERAL aclexplode(d.defaclacl) AS x;

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'tables_and_rls',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'table', c.relname, 'kind', c.relkind,
    'owner', pg_get_userbyid(c.relowner), 'row_level_security', c.relrowsecurity, 'force_row_level_security', c.relforcerowsecurity
  ) ORDER BY n.nspname, c.relname), '[]'::jsonb)
))
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'columns',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', table_schema, 'table', table_name, 'ordinal', ordinal_position,
    'column', column_name, 'data_type', data_type, 'udt_schema', udt_schema,
    'udt_name', udt_name, 'nullable', is_nullable, 'default', column_default,
    'max_length', character_maximum_length, 'precision', numeric_precision,
    'scale', numeric_scale
  ) ORDER BY table_schema, table_name, ordinal_position), '[]'::jsonb)
))
FROM information_schema.columns
WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
  AND table_schema NOT LIKE 'pg_toast%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'constraints',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'table', t.relname, 'name', con.conname,
    'type', con.contype, 'definition', pg_get_constraintdef(con.oid, true)
  ) ORDER BY n.nspname, t.relname, con.conname), '[]'::jsonb)
))
FROM pg_constraint con
JOIN pg_class t ON t.oid = con.conrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'indexes',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', schemaname, 'table', tablename, 'name', indexname, 'definition', indexdef
  ) ORDER BY schemaname, tablename, indexname), '[]'::jsonb)
))
FROM pg_indexes
WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
  AND schemaname NOT LIKE 'pg_toast%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'enum_types',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'type', t.typname,
    'labels', (SELECT jsonb_agg(e.enumlabel ORDER BY e.enumsortorder)
               FROM pg_enum e WHERE e.enumtypid = t.oid)
  ) ORDER BY n.nspname, t.typname), '[]'::jsonb)
))
FROM pg_type t
JOIN pg_namespace n ON n.oid = t.typnamespace
WHERE t.typtype = 'e'
  AND n.nspname NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'policies',
  'items', COALESCE(jsonb_agg(to_jsonb(p) ORDER BY schemaname, tablename, policyname), '[]'::jsonb)
))
FROM pg_policies p
WHERE schemaname NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'table_grants',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'grantor', grantor, 'grantee', grantee, 'schema', table_schema,
    'table', table_name, 'privilege', privilege_type, 'grantable', is_grantable
  ) ORDER BY table_schema, table_name, grantee, privilege_type), '[]'::jsonb)
))
FROM information_schema.table_privileges
WHERE table_schema NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'schema_grants',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'grantor', pg_get_userbyid(x.grantor),
    'grantee', CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END,
    'schema', n.nspname, 'privilege', x.privilege_type,
    'grantable', x.is_grantable
  ) ORDER BY n.nspname, CASE WHEN x.grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(x.grantee) END, x.privilege_type), '[]'::jsonb)
))
FROM pg_namespace n
CROSS JOIN LATERAL aclexplode(COALESCE(n.nspacl, acldefault('n', n.nspowner))) AS x
WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%';

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'triggers',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'table', c.relname, 'name', t.tgname,
    'enabled', t.tgenabled, 'definition', pg_get_triggerdef(t.oid, true)
  ) ORDER BY n.nspname, c.relname, t.tgname), '[]'::jsonb)
))
FROM pg_trigger t
JOIN pg_class c ON c.oid = t.tgrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE NOT t.tgisinternal
  AND n.nspname NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'functions_and_procedures',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', n.nspname, 'name', p.proname,
    'kind', p.prokind, 'identity_arguments', pg_get_function_identity_arguments(p.oid),
    'definition', pg_get_functiondef(p.oid)
  ) ORDER BY n.nspname, p.proname), '[]'::jsonb)
))
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE p.prokind IN ('f', 'p')
  AND n.nspname NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'views',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', schemaname, 'name', viewname, 'definition', definition
  ) ORDER BY schemaname, viewname), '[]'::jsonb)
))
FROM pg_views
WHERE schemaname NOT IN ('pg_catalog', 'information_schema');

SELECT jsonb_pretty(jsonb_build_object(
  'section', 'materialized_views',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'schema', schemaname, 'name', matviewname, 'definition', definition
  ) ORDER BY schemaname, matviewname), '[]'::jsonb)
))
FROM pg_matviews
WHERE schemaname NOT IN ('pg_catalog', 'information_schema');

SELECT to_regclass('cron.job') IS NOT NULL AS has_cron \gset
\if :has_cron
SELECT jsonb_pretty(jsonb_build_object(
  'section', 'scheduled_jobs',
  'items', COALESCE(jsonb_agg(jsonb_build_object(
    'job_id', jobid, 'schedule', schedule, 'command', command,
    'database', database, 'username', username, 'active', active
  ) ORDER BY jobid), '[]'::jsonb)
))
FROM cron.job;
\else
SELECT jsonb_pretty(jsonb_build_object('section', 'scheduled_jobs', 'items', '[]'::jsonb));
\endif

COMMIT;
