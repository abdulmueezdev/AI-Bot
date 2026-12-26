CREATE TABLE IF NOT EXISTS public.user_memories (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    content text NOT NULL CHECK (btrim(content) <> ''),
    valid_from timestamptz NOT NULL DEFAULT now(),
    valid_to timestamptz CHECK (valid_to >= valid_from),
    confidence real NOT NULL DEFAULT 1 CHECK (confidence BETWEEN 0 AND 1),
    embedding extensions.halfvec(512)
);

CREATE INDEX IF NOT EXISTS user_memories_active_owner
    ON public.user_memories (user_id) WHERE valid_to IS NULL;

ALTER TABLE public.user_memories ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.user_memories FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_memories TO authenticated;
DROP POLICY IF EXISTS memory_owner ON public.user_memories;
CREATE POLICY memory_owner ON public.user_memories FOR ALL TO authenticated
    USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- Check the destination account even for privileged transfers without a JWT.
CREATE OR REPLACE FUNCTION public.check_memory_capacity()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT FROM auth.users WHERE id = NEW.user_id AND is_anonymous
    ) THEN
        RETURN NULL;
    END IF;
    -- Transaction snapshots could miss the previous lock holder's commit.
    IF current_setting('transaction_isolation') NOT IN ('read committed', 'read uncommitted') THEN
        RAISE EXCEPTION 'Anonymous memory writes require read committed isolation';
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 0));
    IF EXISTS (
        SELECT FROM public.user_memories
        WHERE user_id = NEW.user_id AND valid_to IS NULL OFFSET 200
    ) THEN
        RAISE EXCEPTION 'Anonymous memory limit exceeded' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END;
$$;
REVOKE ALL ON FUNCTION public.check_memory_capacity() FROM PUBLIC, anon, authenticated;

DROP TRIGGER IF EXISTS memory_capacity ON public.user_memories;
CREATE TRIGGER memory_capacity AFTER INSERT OR UPDATE OF user_id, valid_to
    ON public.user_memories FOR EACH ROW WHEN (NEW.valid_to IS NULL)
    EXECUTE FUNCTION public.check_memory_capacity();

CREATE TABLE IF NOT EXISTS public.user_episodes (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    content text NOT NULL CHECK (btrim(content) <> ''),
    importance smallint NOT NULL CHECK (importance BETWEEN 1 AND 10),
    embedding extensions.halfvec(512),
    created_at timestamptz NOT NULL DEFAULT now(),
    last_accessed_at timestamptz NOT NULL DEFAULT now()
);

-- A moving cutoff cannot appear in an immutable partial index predicate.
CREATE INDEX IF NOT EXISTS user_episodes_ttl_90d ON public.user_episodes (last_accessed_at);
CREATE INDEX IF NOT EXISTS user_episodes_owner ON public.user_episodes (user_id);

CREATE TABLE IF NOT EXISTS public.user_relationship_state (
    user_id uuid PRIMARY KEY DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    state jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(state) = 'object')
);

CREATE TABLE IF NOT EXISTS public.message_feedback (
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    message_id uuid NOT NULL,
    rating text NOT NULL CHECK (rating IN ('up', 'down')),
    reason text,
    prompt_snapshot text NOT NULL,
    response_snapshot text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, message_id)
);

CREATE TABLE IF NOT EXISTS public.memory_extraction_dlq (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    message_id uuid NOT NULL,
    payload jsonb NOT NULL,
    last_error text NOT NULL,
    attempts integer NOT NULL DEFAULT 1 CHECK (attempts > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    next_retry_at timestamptz DEFAULT now()
);

CREATE INDEX IF NOT EXISTS memory_extraction_retry ON public.memory_extraction_dlq (next_retry_at)
    WHERE next_retry_at IS NOT NULL;

DO $$
DECLARE
    target text;
BEGIN
    FOREACH target IN ARRAY ARRAY['user_episodes', 'user_relationship_state',
                                  'message_feedback', 'memory_extraction_dlq']
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', target);
        EXECUTE format('REVOKE ALL ON public.%I FROM PUBLIC, anon, authenticated', target);
        EXECUTE format('DROP POLICY IF EXISTS memory_owner ON public.%I', target);
        EXECUTE format('CREATE POLICY memory_owner ON public.%I FOR ALL TO authenticated
                        USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid())', target);
    END LOOP;
END $$;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.user_episodes, public.user_relationship_state
    TO authenticated;
GRANT SELECT (user_id, message_id, rating, reason, created_at),
    INSERT (user_id, message_id, rating, reason, prompt_snapshot, response_snapshot),
    UPDATE (rating, reason) ON public.message_feedback TO authenticated;
GRANT SELECT (user_id, id, message_id, attempts, created_at, next_retry_at),
    INSERT (user_id, message_id, payload, last_error, attempts, next_retry_at)
    ON public.memory_extraction_dlq TO authenticated;
