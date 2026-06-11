import tkinter as tk

from db import init_db, mark_overdue
from gui import ReminderApp


def main():
    # Инициализация базы
    init_db()
    mark_overdue()

    root = tk.Tk()
    app = ReminderApp(root)
    app.setup_ui()
    app.run()


if __name__ == "__main__":
    main()