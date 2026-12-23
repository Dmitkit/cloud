CREATE TABLE IF NOT EXISTS items (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL CHECK (btrim(name) <> ''),
    description VARCHAR(1000) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO items (name, description) VALUES
    ('Изучить Docker Compose', 'Поднять два контейнера и проверить связь по имени сервиса db.'),
    ('Проверить API', 'Открыть http://localhost:8080/docs и выполнить GET /items.'),
    ('Проверить сохранность данных', 'Перезапустить контейнеры и убедиться, что записи остались в томе db_data.');
