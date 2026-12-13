-- JobHunterMustafa database schema (Supabase Postgres).
-- Phase 0 draft; applied in Phase 1. Run once in Supabase > SQL Editor.

create table if not exists jobs (
  id              bigserial primary key,
  fingerprint     text not null unique,          -- normalized company + title + city
  title           text not null,
  company         text not null,
  location        text,
  work_mode       text,                          -- onsite | hybrid | remote | unknown
  office_days     smallint,
  salary_text     text,
  contract_type   text,
  experience_req  text,
  skills_req      jsonb default '[]',
  dutch_required  text,                          -- e.g. none | A2 | B1 | B2 | C1 | fluent
  education_req   text,
  deadline        date,
  apply_method    text,                          -- email | ats_form | linkedin | indeed | other
  apply_target    text,                          -- public email or apply URL from the ad itself
  contact_name    text,                          -- only if published in the ad / company site
  description     text,
  info_complete   boolean default true,          -- false when only an alert snippet was available
  posted_at       date,
  location_ok     boolean,                       -- passes config/search.yaml location rule
  location_reason text,
  first_seen_at   timestamptz not null default now(),
  last_seen_at    timestamptz not null default now(),
  status          text not null default 'new',   -- new | saved | hidden | expired
  extraction      jsonb,                         -- Phase 2: Claude's structured reading of the ad
  extracted_at    timestamptz
);

create table if not exists job_sources (
  id          bigserial primary key,
  job_id      bigint not null references jobs(id) on delete cascade,
  source      text not null,                     -- adzuna | greenhouse | lever | recruitee | ... | email_alert:linkedin
  source_url  text not null,
  fetched_at  timestamptz not null default now(),
  unique (source, source_url)
);

create table if not exists scores (
  id           bigserial primary key,
  job_id       bigint not null references jobs(id) on delete cascade,
  profile_hash text not null,                    -- re-score when the profile changes
  total        smallint not null check (total between 0 and 100),
  components   jsonb not null,                   -- {must_have: {points, max, evidence:[...]}, ...}
  flags        jsonb not null default '[]',      -- e.g. ["dutch_c1_required", "deadline_soon"]
  explanation  text not null,
  created_at   timestamptz not null default now(),
  unique (job_id, profile_hash)
);

create table if not exists applications (
  id            bigserial primary key,
  job_id        bigint not null references jobs(id),
  status        text not null default 'draft',   -- draft | awaiting_approval | approved | sent | applied_manually | interview | rejected | offer | withdrawn
  cv_pdf_path   text,
  cover_letter  text,
  email_subject text,
  email_body    text,
  email_to      text,
  missing_info  jsonb default '[]',
  approved_at   timestamptz,                     -- set only from Mustafa's explicit approval
  approved_note text,                            -- the approval message, verbatim
  sent_at       timestamptz,
  follow_up_on  date,
  created_at    timestamptz not null default now(),
  updated_at    timestamptz not null default now()
);

-- Hard rule enforced in the database too: nothing can be marked sent without an approval.
alter table applications drop constraint if exists sent_requires_approval;
alter table applications add constraint sent_requires_approval
  check (sent_at is null or approved_at is not null);

create table if not exists runs (
  id           bigserial primary key,
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  source       text,
  fetched      int default 0,
  new_jobs     int default 0,
  errors       jsonb default '[]'
);
-- Supabase no longer exposes new tables to the Data API automatically (changelog 45329).
-- Give ONLY the server key (service_role / sb_secret_) access. The public key gets nothing.
grant select, insert, update, delete on public.jobs, public.job_sources, public.scores,
  public.applications, public.runs to service_role;
grant usage, select on all sequences in schema public to service_role;
