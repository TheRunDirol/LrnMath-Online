-- Initial Supabase PostgreSQL schema. Apply through Flask-Migrate or Supabase SQL editor.
create table if not exists public.profiles (
  id varchar(36) primary key,
  email text, username text, avatar_url text,
  role text not null default 'student' check (role in ('student','teacher','admin')),
  is_active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists public.subjects (
  id text primary key, name text not null, description text not null default '',
  position integer not null default 0, is_active boolean not null default true
);
create table if not exists public.topics (
  id text primary key, subject_id text not null references public.subjects(id),
  name text not null, description text not null default '', position integer not null default 0
);
create table if not exists public.lessons (
  id text primary key, topic_id text not null references public.topics(id),
  title text not null, content jsonb not null default '{}'::jsonb,
  position integer not null default 0, is_published boolean not null default false
);
create table if not exists public.questions (
  id text primary key, topic_id text not null references public.topics(id),
  question_text text not null, question_type text not null default 'choice',
  difficulty text not null default 'medium', explanation text not null default '',
  points integer not null default 1, is_active boolean not null default false,
  created_by varchar(36) references public.profiles(id),
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.question_options (
  id integer generated always as identity primary key,
  question_id text not null references public.questions(id) on delete cascade,
  option_text text not null, position integer not null default 0
);
-- Keep answer keys outside public question payloads. Server-only access.
create table if not exists public.question_answer_keys (
  question_id text primary key references public.questions(id) on delete cascade,
  answer jsonb not null
);
alter table public.questions enable row level security;
alter table public.question_options enable row level security;
alter table public.question_answer_keys enable row level security;
create policy "published questions readable" on public.questions for select to authenticated using (is_active=true);
create policy "options of published questions readable" on public.question_options for select to authenticated using (exists(select 1 from public.questions q where q.id=question_id and q.is_active=true));
-- No client policy is defined for answer keys. Only the trusted API database role may read them.
create table if not exists public.user_progress (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  subject_id text not null, topic_id text not null,
  progress double precision not null default 0 check(progress between 0 and 100),
  completed boolean not null default false, updated_at timestamptz not null default now(),
  unique(user_id, subject_id, topic_id)
);
create table if not exists public.xp_events (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  amount integer not null, reason text not null, idempotency_key text not null,
  created_at timestamptz not null default now(), unique(user_id,idempotency_key)
);
create table if not exists public.achievements (
  id text primary key, name text not null, description text not null default '',
  icon text not null default '', xp_reward integer not null default 0
);
create table if not exists public.user_achievements (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  achievement_id text not null references public.achievements(id),
  earned_at timestamptz not null default now(), unique(user_id,achievement_id)
);
create table if not exists public.user_answers (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  question_id text not null references public.questions(id),
  selected_answer jsonb not null, is_correct boolean not null,
  created_at timestamptz not null default now()
);
create table if not exists public.exam_results (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  score double precision not null, total_questions integer not null,
  correct_answers integer not null, completed_at timestamptz not null default now()
);
create table if not exists public.user_notes (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  title text not null, content text not null default '',
  created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.user_settings (
  user_id varchar(36) primary key references public.profiles(id) on delete cascade,
  pet text not null default 'Луми', preferences jsonb not null default '{}'::jsonb
);
create table if not exists public.user_activity (
  id integer generated always as identity primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  event_key text not null, event_type text not null, payload jsonb not null,
  occurred_at timestamptz not null default now(), unique(user_id,event_key)
);
create table if not exists public.audit_logs (
  id integer generated always as identity primary key,
  actor_id varchar(36) references public.profiles(id),
  action text not null, target_type text, target_id text,
  created_at timestamptz not null default now()
);
alter table public.profiles enable row level security;
alter table public.user_progress enable row level security;
alter table public.xp_events enable row level security;
alter table public.user_achievements enable row level security;
alter table public.user_answers enable row level security;
alter table public.exam_results enable row level security;
alter table public.user_notes enable row level security;
alter table public.user_settings enable row level security;
alter table public.user_activity enable row level security;
alter table public.audit_logs enable row level security;
create policy "profile self read" on public.profiles for select to authenticated using (id=auth.uid()::text);
create policy "profile self update" on public.profiles for update to authenticated using (id=auth.uid()::text) with check (id=auth.uid()::text);
create policy "progress self access" on public.user_progress for all to authenticated using (user_id=auth.uid()::text) with check (user_id=auth.uid()::text);
create policy "xp self read" on public.xp_events for select to authenticated using (user_id=auth.uid()::text);
create policy "achievements self read" on public.user_achievements for select to authenticated using (user_id=auth.uid()::text);
create policy "answers self read" on public.user_answers for select to authenticated using (user_id=auth.uid()::text);
create policy "exams self access" on public.exam_results for all to authenticated using (user_id=auth.uid()::text) with check (user_id=auth.uid()::text);
create policy "notes self access" on public.user_notes for all to authenticated using (user_id=auth.uid()::text) with check (user_id=auth.uid()::text);
create policy "settings self access" on public.user_settings for all to authenticated using (user_id=auth.uid()::text) with check (user_id=auth.uid()::text);
create policy "activity self read" on public.user_activity for select to authenticated using (user_id=auth.uid()::text);
-- Administrative writes and answer keys are intentionally server-side only.
