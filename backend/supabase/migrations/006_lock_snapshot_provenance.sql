REVOKE INSERT ON public.chat_messages, public.message_feedback
    FROM PUBLIC, anon, authenticated;
REVOKE INSERT (user_id, message_id, rating, reason, prompt_snapshot, response_snapshot)
    ON public.message_feedback FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT ON public.chat_messages, public.message_feedback TO service_role;
