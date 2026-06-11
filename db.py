import sqlite3
from datetime import datetime, timedelta
from typing import Optional, List, Tuple, Dict

DB_NAME = "reminders.db"

STATUSES = ["Ожидает", "Готово", "Отменено", "Просрочено"]


def get_connection():
    return sqlite3.connect(DB_NAME)


def init_db():
    """Создаёт таблицу, если её ещё нет."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            trigger_at TEXT NOT NULL,   -- ISO-строка: 2026-06-10 18:30:00
            status TEXT NOT NULL,
            created_at TEXT NOT NULL    -- время создания напоминания
        )
        """
    )
    conn.commit()
    conn.close()


def add_reminder(title: str, description: str, trigger_at: datetime, status: str = "Ожидает") -> int:
    if status not in STATUSES:
        raise ValueError(f"Недопустимый статус: {status}")

    conn = get_connection()
    cursor = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        """
        INSERT INTO reminders (title, description, trigger_at, status, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (title, description, trigger_at.strftime("%Y-%m-%d %H:%M:%S"), status, now_str),
    )
    reminder_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return reminder_id


def get_all_reminders() -> List[Tuple]:
    """Получить все напоминания без фильтра."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, title, description, trigger_at, status, created_at FROM reminders ORDER BY trigger_at"
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_reminders(status: Optional[str] = None) -> List[Tuple]:
    """Получить напоминания, опционально отфильтровав по статусу."""
    conn = get_connection()
    cursor = conn.cursor()
    if status is None:
        cursor.execute(
            "SELECT id, title, description, trigger_at, status, created_at FROM reminders ORDER BY trigger_at"
        )
    else:
        cursor.execute(
            """
            SELECT id, title, description, trigger_at, status, created_at
            FROM reminders
            WHERE status = ?
            ORDER BY trigger_at
            """,
            (status,),
        )
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_due_reminders(grace_seconds: int = 0) -> List[Tuple]:
    """
    Напоминания, которые уже должны сработать.
    grace_seconds — на сколько секунд назад можно смотреть (учёт задержки).
    """
    now = datetime.now()
    if grace_seconds:
        due_time = now - timedelta(seconds=grace_seconds)
    else:
        due_time = now

    due_str = due_time.strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, title, description, trigger_at, status, created_at
        FROM reminders
        WHERE status = 'Ожидает' AND trigger_at <= ?
        ORDER BY trigger_at
        """,
        (due_str,),
    )
    rows = cursor.fetchall()
    conn.close()
    return rows


def sort_by_due_time(reminders: List[Tuple]) -> List[Tuple]:
    """Сортировка списка напоминаний по времени срабатывания (trigger_at)."""
    return sorted(reminders, key=lambda r: r[3])


def mark_overdue() -> None:
    """
    Переводит в 'Просрочено' те напоминания, где статус 'Ожидает'
    и время вышло более чем на минуту назад.
    """
    threshold = datetime.now() - timedelta(minutes=1)
    threshold_str = threshold.strftime("%Y-%m-%d %H:%M:%S")

    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE reminders
        SET status = 'Просрочено'
        WHERE status = 'Ожидает' AND trigger_at < ?
        """,
        (threshold_str,),
    )
    conn.commit()
    conn.close()


def update_status(reminder_id: int, new_status: str) -> None:
    if new_status not in STATUSES:
        raise ValueError(f"Недопустимый статус: {new_status}")
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        UPDATE reminders
        SET status = ?
        WHERE id = ?
        """,
        (new_status, reminder_id),
    )
    conn.commit()
    conn.close()


def delete_reminder(reminder_id: int) -> None:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
    conn.commit()
    conn.close()


def get_reminder_by_id(reminder_id: int) -> Optional[Tuple]:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT id, title, description, trigger_at, status, created_at
        FROM reminders
        WHERE id = ?
        """,
        (reminder_id,),
    )
    row = cursor.fetchone()
    conn.close()
    return row


def get_reminders_count() -> int:
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM reminders")
    (count,) = cursor.fetchone()
    conn.close()
    return count


def get_status_counts() -> Dict[str, int]:
    """
    Возвращает словарь вида {статус: количество}, например:
    {"Ожидает": 3, "Готово": 5, "Просрочено": 2, "Отменено": 1}.
    Отсутствующие статусы возвращаются как 0.
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT status, COUNT(*) 
        FROM reminders
        GROUP BY status
        """
    )
    rows = cursor.fetchall()
    conn.close()

    counts = {s: 0 for s in STATUSES}
    for status, cnt in rows:
        if status in counts:
            counts[status] = cnt
    return counts