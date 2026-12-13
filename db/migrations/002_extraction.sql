-- Phase 2: keep Claude's reading of each ad so it is done once per job.
-- Run once in Supabase > SQL Editor. Safe to run again.
alter table public.jobs add column if not exists extraction jsonb;
alter table public.jobs add column if not exists extracted_at timestamptz;
create index if not exists jobs_extracted_at_idx on public.jobs (extracted_at);

-- Easy view for Supabase > Table Editor: best matches first (current profile only).
create or replace view public.top_matches with (security_invoker = true) as
select s.total as score, s.components->>'band' as band, j.title, j.company, j.location,
       j.work_mode, j.dutch_required, j.deadline, s.flags, s.explanation,
       (select source_url from public.job_sources js where js.job_id = j.id order by js.fetched_at limit 1) as url,
       j.id as job_id, j.first_seen_at
from public.scores s
join public.jobs j on j.id = s.job_id
where s.created_at = (select max(created_at) from public.scores s2 where s2.job_id = s.job_id)
order by s.total desc, j.first_seen_at desc;
revoke all on public.top_matches from anon, authenticated;
grant select on public.top_matches to service_role;
