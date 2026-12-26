BEGIN;
CREATE TABLE IF NOT EXISTS public.etl_checkpoint (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    revision bigint NOT NULL DEFAULT 0 CHECK (revision >= 0),
    requests jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(requests) = 'array'),
    offsets jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(offsets) = 'object')
);
INSERT INTO public.etl_checkpoint DEFAULT VALUES ON CONFLICT DO NOTHING;
ALTER TABLE public.etl_checkpoint ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.etl_checkpoint FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT, UPDATE (revision, requests, offsets) ON public.etl_checkpoint TO service_role;
COMMIT;
