DO $$
BEGIN
    IF to_regclass('public.entity_memory') IS NOT NULL THEN
        EXECUTE 'ALTER TABLE public.entity_memory ENABLE ROW LEVEL SECURITY';
        EXECUTE 'REVOKE ALL ON TABLE public.entity_memory FROM PUBLIC, anon, authenticated';
    END IF;
    IF to_regclass('public.episodic_memory') IS NOT NULL THEN
        EXECUTE 'ALTER TABLE public.episodic_memory ENABLE ROW LEVEL SECURITY';
        EXECUTE 'REVOKE ALL ON TABLE public.episodic_memory FROM PUBLIC, anon, authenticated';
    END IF;
END $$;
