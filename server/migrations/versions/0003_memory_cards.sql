-- Prepared for a later reviewed deployment. This file has not been applied.
begin;
create table if not exists public.memory_cards (
  id varchar(160) primary key,
  topic_id varchar(160) not null references public.topics(id) on delete restrict,
  front text not null,
  back text not null,
  description text not null default '',
  image_url text,
  formulas jsonb not null default '[]'::jsonb,
  is_published boolean not null default false,
  is_archived boolean not null default false,
  version integer not null default 1,
  created_by varchar(36) not null references public.profiles(id),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists ix_memory_cards_topic_id on public.memory_cards(topic_id);
create table if not exists public.user_memory_card_reviews (
  event_id varchar(160) primary key,
  user_id varchar(36) not null references public.profiles(id) on delete cascade,
  card_id varchar(160) not null references public.memory_cards(id) on delete restrict,
  result varchar(12) not null check (result in ('known','repeat')),
  reviewed_at timestamptz not null default now()
);
create index if not exists ix_user_memory_card_reviews_user_id on public.user_memory_card_reviews(user_id);
create index if not exists ix_user_memory_card_reviews_card_id on public.user_memory_card_reviews(card_id);
alter table public.memory_cards enable row level security;
alter table public.user_memory_card_reviews enable row level security;
revoke all on public.memory_cards, public.user_memory_card_reviews from anon, authenticated;
commit;
