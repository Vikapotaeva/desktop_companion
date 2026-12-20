CREATE TABLE IF NOT EXISTS app_rules (
    id SERIAL PRIMARY KEY,
    pattern VARCHAR(255) NOT NULL UNIQUE,
    match_type VARCHAR(20) NOT NULL CHECK (match_type IN ('bundle_id', 'domain')),
    category VARCHAR(20) NOT NULL CHECK (category IN ('productive', 'distracting', 'neutral'))
);

INSERT INTO app_rules (pattern, match_type, category)
VALUES
    ('com.openai.chat', 'bundle_id', 'productive'),
    ('com.openai.codex', 'bundle_id', 'productive'),
    ('com.google.GeminiMacOS', 'bundle_id', 'productive'),
    ('com.apple.Terminal', 'bundle_id', 'productive'),
    ('com.googlecode.iterm2', 'bundle_id', 'productive'),
    ('com.jetbrains.pycharm', 'bundle_id', 'productive'),
    ('com.microsoft.VSCode', 'bundle_id', 'productive'),
    ('github.com', 'domain', 'productive'),
    ('chatgpt.com', 'domain', 'productive'),
    ('gemini.google.com', 'domain', 'productive'),
    ('stackoverflow.com', 'domain', 'productive'),
    ('docs.python.org', 'domain', 'productive'),
    ('python.org', 'domain', 'productive'),
    ('wikipedia.org', 'domain', 'productive'),
    ('postgresql.org', 'domain', 'productive'),
    ('leetcode.com', 'domain', 'productive'),
    ('habr.com', 'domain', 'productive'),
    ('reddit.com', 'domain', 'distracting'),
    ('t.me', 'domain', 'distracting'),
    ('vk.com', 'domain', 'distracting'),
    ('youtube.com', 'domain', 'distracting'),
    ('netflix.com', 'domain', 'distracting'),
    ('instagram.com', 'domain', 'distracting'),
    ('tiktok.com', 'domain', 'distracting'),
    ('twitch.tv', 'domain', 'distracting'),
    ('pinterest.com', 'domain', 'distracting'),
    ('figma.com', 'domain', 'neutral'),
    ('google.com', 'domain', 'neutral')
ON CONFLICT (pattern) DO NOTHING;
