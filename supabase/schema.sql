-- Orbital Station AI accounts, credits, and redemption codes.
-- Run this once in Supabase Dashboard -> SQL Editor.

-- 1. Profile / credit balance
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  credits integer not null default 10 check (credits >= 0),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

drop policy if exists "profiles_select_own" on public.profiles;
create policy "profiles_select_own"
  on public.profiles for select
  to authenticated
  using (auth.uid() = id);

revoke all on table public.profiles from anon, authenticated;
grant select on table public.profiles to authenticated;

-- 2. AI request reservations (prevents double-spend and allows refunds)
create table if not exists public.ai_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  status text not null default 'pending' check (status in ('pending', 'success', 'refunded')),
  created_at timestamptz not null default now(),
  finished_at timestamptz
);
alter table public.ai_requests enable row level security;
revoke all on table public.ai_requests from anon, authenticated;

-- 3. Redeem codes (sold/generated manually by the owner)
create table if not exists public.redeem_codes (
  code text primary key,
  credits integer not null check (credits > 0),
  used_by uuid references auth.users(id),
  used_at timestamptz,
  created_at timestamptz not null default now()
);
alter table public.redeem_codes enable row level security;
revoke all on table public.redeem_codes from anon, authenticated;

-- 4. Give every new account 10 free messages
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (id, credits)
  values (new.id, 10)
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();

-- Backfill existing users (safe to run repeatedly; does not reset balances)
insert into public.profiles (id, credits)
select id, 10 from auth.users
on conflict (id) do nothing;

-- 5. Read own balance
create or replace function public.get_my_credits()
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
  current_credits integer;
begin
  if auth.uid() is null then
    raise exception 'not authenticated';
  end if;
  select credits into current_credits from public.profiles where id = auth.uid();
  return coalesce(current_credits, 0);
end;
$$;

-- 6. Reserve exactly one credit before an AI request
create or replace function public.begin_ai_request()
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  new_credits integer;
  request_id uuid;
begin
  if uid is null then
    raise exception 'not authenticated';
  end if;

  update public.profiles
    set credits = credits - 1, updated_at = now()
    where id = uid and credits > 0
    returning credits into new_credits;

  if new_credits is null then
    return null;
  end if;

  insert into public.ai_requests (user_id)
  values (uid)
  returning id into request_id;

  return jsonb_build_object('request_id', request_id, 'credits', new_credits);
end;
$$;

-- 7. Finalize request; refund one credit if the upstream request failed
create or replace function public.finish_ai_request(p_request_id uuid, p_success boolean)
returns integer
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  req public.ai_requests%rowtype;
  current_credits integer;
begin
  if uid is null then
    raise exception 'not authenticated';
  end if;

  select * into req
  from public.ai_requests
  where id = p_request_id and user_id = uid
  for update;

  if not found or req.status <> 'pending' then
    return null;
  end if;

  if p_success then
    update public.ai_requests
      set status = 'success', finished_at = now()
      where id = req.id;
  else
    update public.profiles
      set credits = credits + 1, updated_at = now()
      where id = uid
      returning credits into current_credits;

    update public.ai_requests
      set status = 'refunded', finished_at = now()
      where id = req.id;
  end if;

  select credits into current_credits from public.profiles where id = uid;
  return coalesce(current_credits, 0);
end;
$$;

-- 8. Redeem a code and add credits atomically
create or replace function public.redeem_code(p_code text)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  uid uuid := auth.uid();
  code_row public.redeem_codes%rowtype;
  current_credits integer;
begin
  if uid is null then
    raise exception 'not authenticated';
  end if;

  if p_code is null or length(trim(p_code)) = 0 then
    return jsonb_build_object('ok', false, 'message', '请输入兑换码');
  end if;

  select * into code_row
  from public.redeem_codes
  where code = upper(trim(p_code))
  for update;

  if not found or code_row.used_by is not null then
    return jsonb_build_object('ok', false, 'message', '兑换码无效或已使用');
  end if;

  update public.redeem_codes
    set used_by = uid, used_at = now()
    where code = code_row.code;

  update public.profiles
    set credits = credits + code_row.credits, updated_at = now()
    where id = uid
    returning credits into current_credits;

  return jsonb_build_object('ok', true, 'credits', coalesce(current_credits, 0), 'added', code_row.credits);
end;
$$;

-- 9. Permissions: authenticated users only; tables are accessed via functions
revoke all on function public.get_my_credits() from public, anon;
revoke all on function public.begin_ai_request() from public, anon;
revoke all on function public.finish_ai_request(uuid, boolean) from public, anon;
revoke all on function public.redeem_code(text) from public, anon;

grant execute on function public.get_my_credits() to authenticated;
grant execute on function public.begin_ai_request() to authenticated;
grant execute on function public.finish_ai_request(uuid, boolean) to authenticated;
grant execute on function public.redeem_code(text) to authenticated;

-- Quick examples for the owner (run manually, not part of the app):
-- New 50-message code:
--   insert into public.redeem_codes (code, credits) values ('ORBIT-7K2M-9QX4', 50);
-- Manual add 50 credits to an email:
--   update public.profiles set credits = credits + 50
--   where id = (select id from auth.users where email = 'user@example.com');
