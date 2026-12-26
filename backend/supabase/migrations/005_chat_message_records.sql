CREATE TABLE IF NOT EXISTS public.chat_messages (
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
    message_id uuid NOT NULL,
    clone_id text NOT NULL CHECK (btrim(clone_id) <> ''),
    prompt_snapshot text NOT NULL CHECK (btrim(prompt_snapshot) <> ''),
    response_snapshot text NOT NULL CHECK (btrim(response_snapshot) <> ''),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, message_id)
);

CREATE INDEX IF NOT EXISTS chat_messages_owner_created
    ON public.chat_messages (user_id, created_at DESC);

ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.chat_messages FROM PUBLIC, anon, authenticated;
DROP POLICY IF EXISTS memory_owner ON public.chat_messages;
CREATE POLICY memory_owner ON public.chat_messages FOR ALL TO authenticated
    USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());

-- Insert-only provenance prevents clients from altering snapshots after completion.
GRANT SELECT, INSERT ON public.chat_messages TO authenticated;
