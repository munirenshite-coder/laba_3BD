import psycopg2
import csv
from typing import Dict, List, Optional, Any, Tuple


class PGTable:
    def __init__(self, db_config: Dict, table_name: str):
        self.db_config = db_config
        self.table = table_name
        self.conn = psycopg2.connect(**db_config)
        self.cur = self.conn.cursor()

    def _exec(self, query: str, params: tuple = None, fetch: bool = False):
        self.cur.execute(query, params or ())
        if fetch:
            if self.cur.description:
                cols = [d[0] for d in self.cur.description]
                return [dict(zip(cols, r)) for r in self.cur.fetchall()]
            return []
        self.conn.commit()
        return self.cur.rowcount

    # СТАРЫЕ МЕТОДЫ (create_table, insert, read, join и т.д. остаются без изменений)
    def create_table(self, columns: Dict[str, str]):
        cols = ', '.join(f'"{k}" {v}' for k, v in columns.items())
        self._exec(f'CREATE TABLE IF NOT EXISTS "{self.table}" (id SERIAL PRIMARY KEY, {cols})')

    def insert(self, data: Dict) -> int:
        keys = ', '.join(f'"{k}"' for k in data)
        vals = ', '.join(['%s'] * len(data))
        return self._exec(f'INSERT INTO "{self.table}" ({keys}) VALUES ({vals})', tuple(data.values()))

    # НОВЫЕ МЕТОДЫ

    # 1. Вывод конкретного столбца в порядке убывания или возрастания
    def get_sorted_column(self, column: str, desc: bool = False) -> List[Dict]:
        order = "DESC" if desc else "ASC"
        query = f'SELECT "{column}" FROM "{self.table}" ORDER BY "{column}" {order}'
        return self._exec(query, fetch=True)

    # 2. Вывод диапазона строк по айди
    def get_id_range(self, start_id: int, end_id: int) -> List[Dict]:
        query = f'SELECT * FROM "{self.table}" WHERE id BETWEEN %s AND %s'
        return self._exec(query, (start_id, end_id), fetch=True)

    # 3. Удаление диапазона строк по айди
    def delete_id_range(self, start_id: int, end_id: int) -> int:
        query = f'DELETE FROM "{self.table}" WHERE id BETWEEN %s AND %s'
        return self._exec(query, (start_id, end_id))

    # 4. Вывод структуры таблицы
    def get_structure(self) -> List[Dict]:
        query = """
            SELECT column_name, data_type, is_nullable 
            FROM information_schema.columns 
            WHERE table_name = %s
            ORDER BY ordinal_position
        """
        return self._exec(query, (self.table,), fetch=True)

    # 5. Вывод строки содержащей конкретное значение в конкретном столбце
    def find_by_value(self, column: str, value: Any) -> List[Dict]:
        query = f'SELECT * FROM "{self.table}" WHERE "{column}" = %s'
        return self._exec(query, (value,), fetch=True)

    # 6. Удаление таблицы
    def drop_table(self):
        query = f'DROP TABLE IF EXISTS "{self.table}" CASCADE'
        return self._exec(query)

    # 7. Добавление и удаление нового столбца
    def add_column(self, col_name: str, col_type: str):
        query = f'ALTER TABLE "{self.table}" ADD COLUMN "{col_name}" {col_type}'
        return self._exec(query)

    def drop_column(self, col_name: str):
        query = f'ALTER TABLE "{self.table}" DROP COLUMN "{col_name}"'
        return self._exec(query)

    # 8. Экспорт и импорт таблицы в csv
    def export_to_csv(self, filename: str):
        data = self._exec(f'SELECT * FROM "{self.table}"', fetch=True)
        if not data:
            print("Нет данных для экспорта.")
            return
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=data[0].keys())
            writer.writeheader()
            writer.writerows(data)
        print(f"Таблица экспортирована в {filename}")

    def import_from_csv(self, filename: str):
        with open(filename, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Удаляем id, чтобы PostgreSQL назначил его автоматически через SERIAL
                if 'id' in row:
                    del row['id']
                self.insert(row)
        print(f"Данные из {filename} импортированы в {self.table}")

    # КОНТЕКСТНЫЙ МЕНЕДЖЕР
    def close(self):
        if hasattr(self, 'cur') and self.cur: self.cur.close()
        if hasattr(self, 'conn') and self.conn: self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# ПРИМЕР ИСПОЛЬЗОВАНИЯ
if __name__ == '__main__':
    config = {
        'port': 5432, 'dbname': 'postgres', 'user': 'admin',
        'password': 'password', 'host': 'localhost'
    }

    try:
        with PGTable(config, 'users') as db:
            # Сброс для чистоты эксперимента
            db.drop_table()
            db.create_table({'name': 'TEXT', 'age': 'INT', 'email': 'TEXT'})

            # Заполнение
            db.insert({'name': 'Ivan', 'age': 20, 'email': 'ivan@mail.com'})
            db.insert({'name': 'Dmitry', 'age': 25, 'email': 'dima@mail.com'})
            db.insert({'name': 'Alex', 'age': 35, 'email': 'alex@mail.com'})

            # 1. Сортировка столбца 'age' по убыванию
            print("\nВозраст по убыванию:", db.get_sorted_column('age', desc=True))

            # 2. Диапазон по ID
            print("Диапазон ID 1-2:", db.get_id_range(1, 2))

            # 4. Структура таблицы
            print("\nСтруктура таблицы:")
            for col in db.get_structure():
                print(f"- {col['column_name']} ({col['data_type']})")

            # 5. Поиск по значению
            print("\nПоиск 'Dmitry':", db.find_by_value('name', 'Dmitry'))

            # 7. Управление колонками
            db.add_column('phone', 'TEXT')
            print("Колонка 'phone' добавлена.")
            db.drop_column('email')
            print("Колонка 'email' удалена.")

            # 8. CSV Экспорт/Импорт
            db.export_to_csv('users_backup.csv')

            # 3. Удаление диапазона и 6. Удаление таблицы (для примера)
            # db.delete_id_range(1, 1)
            # db.drop_table()

    except Exception as e:
        print(f"Ошибка: {e}")