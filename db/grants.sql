-- Supabase no longer exposes new tables to the Data API automatically (changelog 45329).
-- Give ONLY the server key (service_role / sb_secret_) access. The public key gets nothing.
grant select, insert, update, delete on public.jobs, public.job_sources, public.scores,
  public.applications, public.runs to service_role;
grant usage, select on all sequences in schema public to service_role;
