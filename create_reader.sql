CREATE ROLE agent_reader LOGIN PASSWORD 'choose_a_password';
GRANT USAGE ON SCHEMA pulse TO agent_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA pulse TO agent_reader;