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
