begin;

-- Only keep a digest of the address. Supabase Auth owns the actual code.
create table public.myspace_email_challenges (
    address_hash text not null,
    purpose text not null check (purpose in ('signup', 'recovery')),
    issued_at timestamptz not null default now(),
    attempts integer not null default 0,
    primary key (address_hash, purpose)
);
alter table public.myspace_email_challenges enable row level security;
revoke all on public.myspace_email_challenges from public, anon, authenticated;

create function public.myspace_email_challenge(address text, flow text, operation text)
returns boolean language plpgsql security definer set search_path = ''
as $$
declare
    digest text := encode(sha256(convert_to(lower(trim(address)), 'UTF8')), 'hex');
begin
    if operation = 'ready' then
        return to_regprocedure('public.myspace_email_profile(uuid,boolean)') is not null;
    elsif operation = 'eligible' then
        if flow = 'recovery' then
            return exists(select 1 from public.yourspace_users
                where lower(trim(email)) = lower(trim(address)) and auth_user_id is not null);
        end if;
        return not exists(select 1 from public.yourspace_users where lower(trim(email)) = lower(trim(address)));
    elsif operation = 'issue' then
        delete from public.myspace_email_challenges where issued_at < now() - interval '10 minutes';
        insert into public.myspace_email_challenges as c (address_hash, purpose)
        values (digest, flow)
        on conflict (address_hash, purpose) do update set attempts = 0, issued_at = now()
            where c.issued_at <= now() - interval '60 seconds';
        return found;
    elsif operation = 'attempt' then
        update public.myspace_email_challenges set attempts = attempts + 1
        where address_hash = digest and purpose = flow and attempts < 5
            and issued_at > now() - interval '10 minutes';
        return found;
    end if;
    return false;
end;
$$;
revoke all on function public.myspace_email_challenge(text,text,text) from public, anon, authenticated;
grant execute on function public.myspace_email_challenge(text,text,text) to service_role;

-- Invalidate MySpace cookies even if a password was reset outside the app.
create function public.myspace_revoke_password_sessions()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
    delete from public.yourspace_sessions s using public.yourspace_users u
    where s.user_id = u.id and u.auth_user_id = new.id;
    return new;
end;
$$;
revoke all on function public.myspace_revoke_password_sessions() from public, anon, authenticated;
create trigger myspace_password_changed after update of encrypted_password on auth.users
    for each row when (old.encrypted_password is distinct from new.encrypted_password)
    execute function public.myspace_revoke_password_sessions();
commit;
