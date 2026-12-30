begin;

-- Abort on existing duplicate addresses. Never combine accounts by email.
create unique index myspace_profile_email on public.yourspace_users (lower(trim(email)));
alter table public.yourspace_users
    alter column google_sub drop not null,
    add column auth_user_id uuid unique references auth.users(id),
    add constraint myspace_identity_required check (google_sub is not null or auth_user_id is not null);

create function public.myspace_email_profile(identity_id uuid, register_profile boolean)
returns setof public.yourspace_users
language plpgsql security definer set search_path = ''
as $$
begin
    if register_profile then
        insert into public.yourspace_users (auth_user_id, email, name)
        select a.id, lower(a.email), left(trim(a.raw_user_meta_data->>'name'), 80)
        from auth.users a
        where a.id = identity_id and a.email_confirmed_at is not null
          and length(trim(a.raw_user_meta_data->>'name')) >= 2
        on conflict (auth_user_id) do nothing;
    end if;
    return query select u.* from public.yourspace_users u
        join auth.users a on a.id = u.auth_user_id
        where a.id = identity_id and a.email_confirmed_at is not null
          and lower(a.email) = lower(u.email);
end;
$$;
revoke all on function public.myspace_email_profile(uuid, boolean) from public, anon, authenticated;
grant execute on function public.myspace_email_profile(uuid, boolean) to service_role;

-- Finish credential cleanup in the same transaction as myspace_delete_account.
create function public.myspace_remove_email_identity()
returns trigger language plpgsql security definer set search_path = ''
as $$
begin
    delete from auth.users where id = old.auth_user_id;
    return old;
end;
$$;
revoke all on function public.myspace_remove_email_identity() from public, anon, authenticated;
create trigger myspace_remove_email_identity after delete on public.yourspace_users
    for each row when (old.auth_user_id is not null)
    execute function public.myspace_remove_email_identity();
commit;
