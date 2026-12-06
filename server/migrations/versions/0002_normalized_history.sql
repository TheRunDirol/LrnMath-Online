-- Additive production SQL matching Alembic revision b760c9a821d4.
-- Run once via Flask-Migrate on a configured project database; it is not applied by import scripts.
alter table public.topics add column if not exists is_active boolean not null default true;
alter table public.topics add column if not exists content_status text not null default 'missing';
alter table public.lessons add column if not exists content_status text not null default 'partial';
alter table public.questions add column if not exists hint text not null default '';
alter table public.questions add column if not exists image_url text;
alter table public.questions add column if not exists formulas jsonb not null default '[]'::jsonb;
alter table public.question_answer_keys add column if not exists validator text not null default 'builtin';
alter table public.user_notes add column if not exists created_at timestamptz not null default now();
alter table public.questions add column if not exists created_by varchar(36) references public.profiles(id);
alter table public.questions add column if not exists created_at timestamptz not null default now();
alter table public.questions add column if not exists updated_at timestamptz not null default now();
create table if not exists public.sync_events (
 id integer generated always as identity primary key,
 user_id text not null references public.profiles(id) on delete cascade,
 event_key varchar(128) not null,event_type varchar(80) not null,payload jsonb not null,
 applied_at timestamptz not null default now(),unique(user_id,event_key)
);
alter table public.sync_events enable row level security;
alter table public.xp_events add column if not exists is_historical boolean not null default false;
alter table public.user_notes add column if not exists client_id text;
create unique index if not exists uq_user_notes_user_client on public.user_notes(user_id, client_id) where client_id is not null;
alter table public.exam_results add column if not exists external_id text;
alter table public.exam_results add column if not exists details jsonb not null default '[]'::jsonb;
alter table public.exam_results add column if not exists is_historical boolean not null default false;
create unique index if not exists uq_exam_results_user_external on public.exam_results(user_id, external_id) where external_id is not null;

create table if not exists public.historical_attempts (
 id integer generated always as identity primary key,
 user_id varchar(36) not null references public.profiles(id) on delete cascade,
 source_id text not null, question_id text references public.questions(id),
 subject text not null default '', topic text not null default '', prompt text not null default '',
 answer text not null default '', expected text not null default '', locally_correct boolean not null default false,
 is_historical boolean not null default true, created_at timestamptz not null default now(),
 unique(user_id,source_id)
);
create table if not exists public.mistake_records (
 id integer generated always as identity primary key,
 user_id varchar(36) not null references public.profiles(id) on delete cascade,
 source_id text not null, subject text not null default '', topic text not null default '',
 prompt text not null default '', answer text not null default '', resolved boolean not null default false,
 status varchar(16) not null default 'open', times_missed integer not null default 1, last_review_answer text not null default '',
 is_historical boolean not null default true, created_at timestamptz not null default now(),
 unique(user_id,source_id)
);
alter table public.mistake_records add column if not exists status varchar(16) not null default 'open';
alter table public.mistake_records add column if not exists times_missed integer not null default 1;
alter table public.mistake_records add column if not exists last_review_answer text not null default '';
update public.mistake_records set status=case when resolved then 'resolved' else 'open' end where status='open' and resolved;
create table if not exists public.historical_imports (
 id integer generated always as identity primary key,
 user_id varchar(36) not null references public.profiles(id) on delete cascade,
 source_hash char(64) not null, imported_at timestamptz not null default now(),
 record_count integer not null default 0, unique(user_id,source_hash)
);
create table if not exists public.user_pets (
 user_id varchar(36) primary key references public.profiles(id) on delete cascade,
 pet_type text not null default 'Луми', display_name text not null default 'Луми',
 state jsonb not null default '{}'::jsonb, updated_at timestamptz not null default now()
);

-- Keep legacy unmatched progress intact while enforcing canonical references
-- for all writes made after this migration.
do $$ begin
  if not exists (select 1 from pg_constraint where conname='fk_user_progress_subject_catalog') then
    alter table public.user_progress add constraint fk_user_progress_subject_catalog
      foreign key(subject_id) references public.subjects(id) on delete restrict not valid;
  end if;
  if not exists (select 1 from pg_constraint where conname='fk_user_progress_topic_catalog') then
    alter table public.user_progress add constraint fk_user_progress_topic_catalog
      foreign key(topic_id) references public.topics(id) on delete restrict not valid;
  end if;
end $$;

create table if not exists public.user_lesson_progress (
 id integer generated always as identity primary key,
 user_id varchar(36) not null references public.profiles(id) on delete cascade,
 lesson_id text not null references public.lessons(id) on delete cascade,
 completed_at timestamptz not null default now(), is_historical boolean not null default false,
 unique(user_id,lesson_id)
);
create index if not exists ix_user_lesson_progress_user_id on public.user_lesson_progress(user_id);
create index if not exists ix_user_lesson_progress_lesson_id on public.user_lesson_progress(lesson_id);
alter table public.user_lesson_progress enable row level security;
drop policy if exists "lesson progress self read" on public.user_lesson_progress;
create policy "lesson progress self read" on public.user_lesson_progress for select to authenticated using(user_id=auth.uid()::text);

alter table public.historical_attempts enable row level security;
alter table public.mistake_records enable row level security;
alter table public.historical_imports enable row level security;
alter table public.user_pets enable row level security;
drop policy if exists "historical attempts self access" on public.historical_attempts;
create policy "historical attempts self access" on public.historical_attempts for all to authenticated using(user_id=auth.uid()::text) with check(user_id=auth.uid()::text);
drop policy if exists "mistakes self access" on public.mistake_records;
create policy "mistakes self access" on public.mistake_records for all to authenticated using(user_id=auth.uid()::text) with check(user_id=auth.uid()::text);
drop policy if exists "imports self read" on public.historical_imports;
create policy "imports self read" on public.historical_imports for select to authenticated using(user_id=auth.uid()::text);
drop policy if exists "pets self access" on public.user_pets;
create policy "pets self access" on public.user_pets for all to authenticated using(user_id=auth.uid()::text) with check(user_id=auth.uid()::text);

-- All user writes go through the Flask API, where JWT ownership, validation and
-- idempotency are enforced. The browser's anon key is read-only for user data.
drop policy if exists "profile self update" on public.profiles;
drop policy if exists "progress self access" on public.user_progress;
drop policy if exists "exams self access" on public.exam_results;
drop policy if exists "notes self access" on public.user_notes;
drop policy if exists "settings self access" on public.user_settings;
drop policy if exists "historical attempts self access" on public.historical_attempts;
drop policy if exists "mistakes self access" on public.mistake_records;
drop policy if exists "pets self access" on public.user_pets;
drop policy if exists "progress self read" on public.user_progress;
drop policy if exists "exams self read" on public.exam_results;
drop policy if exists "notes self read" on public.user_notes;
drop policy if exists "settings self read" on public.user_settings;
drop policy if exists "historical attempts self read" on public.historical_attempts;
drop policy if exists "mistakes self read" on public.mistake_records;
drop policy if exists "pets self read" on public.user_pets;
create policy "progress self read" on public.user_progress for select to authenticated using(user_id=auth.uid()::text);
create policy "exams self read" on public.exam_results for select to authenticated using(user_id=auth.uid()::text);
create policy "notes self read" on public.user_notes for select to authenticated using(user_id=auth.uid()::text);
create policy "settings self read" on public.user_settings for select to authenticated using(user_id=auth.uid()::text);
create policy "historical attempts self read" on public.historical_attempts for select to authenticated using(user_id=auth.uid()::text);
create policy "mistakes self read" on public.mistake_records for select to authenticated using(user_id=auth.uid()::text);
create policy "pets self read" on public.user_pets for select to authenticated using(user_id=auth.uid()::text);

alter table public.subjects enable row level security;
alter table public.topics enable row level security;
alter table public.lessons enable row level security;
alter table public.achievements enable row level security;
drop policy if exists "active subjects readable" on public.subjects;
create policy "active subjects readable" on public.subjects for select to authenticated using(is_active=true);
drop policy if exists "active topics readable" on public.topics;
create policy "active topics readable" on public.topics for select to authenticated using(is_active=true);
drop policy if exists "published lessons readable" on public.lessons;
create policy "published lessons readable" on public.lessons for select to authenticated using(is_published=true);
drop policy if exists "achievements readable" on public.achievements;
create policy "achievements readable" on public.achievements for select to authenticated using(true);

-- Never allow a browser Supabase session to promote its own profile role.
create or replace function public.prevent_self_role_change() returns trigger
language plpgsql security definer set search_path=public as $$
begin
  if old.role is distinct from new.role and auth.uid() is not null then
    raise exception 'Profile role can only be changed by a trusted server operation';
  end if;
  return new;
end;
$$;
drop trigger if exists profiles_prevent_self_role_change on public.profiles;
create trigger profiles_prevent_self_role_change before update on public.profiles
for each row execute function public.prevent_self_role_change();

-- A single case-insensitive username and a least-privilege profile at sign-up.
create unique index if not exists uq_profiles_username_lower on public.profiles (lower(username));
create or replace function public.create_lrnm_auth_profile()
returns trigger language plpgsql security definer set search_path=public as $$
declare handle text;
begin
  handle := nullif(trim(left(coalesce(new.raw_user_meta_data->>'username',''),32)), '');
  if handle !~ '^[A-Za-z0-9_.-]{3,32}$' then handle := null; end if;
  insert into public.profiles(id,email,username,role,is_active,created_at,updated_at)
  values(new.id::text,new.email,handle,'student',true,now(),now())
  on conflict (id) do update set email=excluded.email,
    username=coalesce(public.profiles.username,excluded.username),updated_at=now();
  return new;
end; $$;
drop trigger if exists lrnm_auth_profile_created on auth.users;
create trigger lrnm_auth_profile_created after insert on auth.users
for each row execute function public.create_lrnm_auth_profile();
