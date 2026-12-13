-- Phase 3: tailored application drafts. Run once in Supabase > SQL Editor. Safe to run again.
alter table public.applications add column if not exists tailoring jsonb;
alter table public.applications add column if not exists profile_hash text;
create unique index if not exists applications_one_per_job on public.applications (job_id);

-- Easy view: drafts waiting for Mustafa, best match first.
create or replace view public.drafts as
select a.id as application_id, a.status, s.total as score, j.title, j.company, j.location,
       a.missing_info as gaps, a.tailoring->'fact_check' as fact_check, a.email_to,
       a.cover_letter, a.tailoring->>'summary' as cv_summary,
       (select source_url from public.job_sources js where js.job_id = j.id order by js.fetched_at limit 1) as url,
       a.created_at
from public.applications a
join public.jobs j on j.id = a.job_id
left join lateral (select total from public.scores s2 where s2.job_id = j.id order by created_at desc limit 1) s on true
where a.status in ('awaiting_approval', 'needs_review')
order by s.total desc nulls last, a.created_at desc;
alter view public.drafts set (security_invoker = true);
revoke all on public.drafts from anon, authenticated;
grant select on public.drafts to service_role;
