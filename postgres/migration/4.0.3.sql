UPDATE "form_models"
SET "settings" = jsonb_set(
    ("settings" - 'change_form') || (("settings"->'unique_url') - ARRAY['expiration', 'change_form']),
    '{unique_url}',
    CASE WHEN "settings"->'unique_url' ? 'expiration'
         THEN jsonb_build_object('expiration', "settings"->'unique_url'->'expiration')
         ELSE '{}'::jsonb
    END
)
WHERE "module" = 'verifier' AND jsonb_typeof("settings"->'unique_url') = 'object';

UPDATE "form_model_settings"
SET "settings" = jsonb_set(
    ("settings" - 'change_form') || (("settings"->'unique_url') - ARRAY['expiration', 'change_form']),
    '{unique_url}',
    CASE WHEN "settings"->'unique_url' ? 'expiration'
         THEN jsonb_build_object('expiration', "settings"->'unique_url'->'expiration')
         ELSE '{}'::jsonb
    END
)
WHERE "module" = 'verifier' AND jsonb_typeof("settings"->'unique_url') = 'object';

UPDATE "form_model_settings"
SET "settings" = "settings" || '{"update_supplier": true}'::jsonb
WHERE "module" = 'verifier'  AND NOT "settings" ? 'update_supplier';

ALTER TABLE "ai_llm" ADD COLUMN "username" VARCHAR(255);

UPDATE ai_llm
SET json_content = replace(json_content::text, '##FILE_NAME##', '##ENCODED_FILECONTENT##')::jsonb
WHERE json_content::text LIKE '%##FILE_NAME##%';
