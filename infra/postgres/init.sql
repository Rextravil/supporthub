-- Executado automaticamente pelo container do PostgreSQL na PRIMEIRA
-- inicialização (volume vazio). Cria um banco lógico por microsserviço
-- (padrão "database per service"): cada serviço só acessa o seu banco.
CREATE DATABASE tickets_db;
CREATE DATABASE kb_db;
