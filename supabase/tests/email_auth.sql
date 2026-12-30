-- Disposable test database only. Roll back all fixtures.
begin;
do $$
declare
    uid uuid := gen_random_uuid();
    address text := uid::text || '@example.invalid';
    profile_id text;
begin
    assert public.myspace_email_challenge('', 'signup', 'ready');
    assert public.myspace_email_challenge(address, 'signup', 'eligible');
    assert not public.myspace_email_challenge(address, 'recovery', 'eligible');
    assert public.myspace_email_challenge(address, 'signup', 'issue');
    assert not public.myspace_email_challenge(upper(address), 'signup', 'issue');
    assert not public.myspace_email_challenge(address, 'recovery', 'attempt');
    for i in 1..5 loop
        assert public.myspace_email_challenge(address, 'signup', 'attempt');
    end loop;
    assert not public.myspace_email_challenge(address, 'signup', 'attempt');
    assert public.myspace_email_challenge(address, 'recovery', 'issue');
    update public.myspace_email_challenges set issued_at = now() - interval '10 minutes'
        where address_hash = encode(sha256(convert_to(address,'UTF8')), 'hex');
    assert not public.myspace_email_challenge(address, 'recovery', 'attempt');

    insert into auth.users(id, email, raw_user_meta_data)
        values (uid, address, '{"name":"Test Owner"}'::jsonb);
    assert not exists(select 1 from public.myspace_email_profile(uid, true));
    update auth.users set email_confirmed_at = now() where id = uid;
    select id into strict profile_id from public.myspace_email_profile(uid, true);
    assert not public.myspace_email_challenge(address, 'signup', 'eligible');
    assert public.myspace_email_challenge(address, 'recovery', 'eligible');
    assert (select id from public.myspace_email_profile(uid, false)) = profile_id;
    insert into public.yourspace_sessions(token_hash,user_id,expires_at)
        values (repeat('a',64),profile_id,now()+interval '1 day');
    update auth.users set encrypted_password = 'test' where id = uid;
    assert not exists(select 1 from public.yourspace_sessions where user_id = profile_id);
    insert into public.yourspace_sessions(token_hash,user_id,expires_at)
        values (repeat('b',64),profile_id,now()+interval '1 day');
    assert public.myspace_delete_account(profile_id,repeat('b',64),null) = '{"projects":[]}'::jsonb;
    assert public.myspace_delete_account(profile_id,repeat('b',64),'[]'::jsonb) = '{"deleted":true}'::jsonb;
    assert not exists(select 1 from auth.users where id = uid);
end;
$$;
rollback;
