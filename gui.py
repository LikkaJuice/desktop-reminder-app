import tkinter as tk
from tkinter import ttk, messagebox
from datetime import datetime, timedelta
from typing import Optional, List

from db import (
    add_reminder,
    get_reminders,
    update_status,
    delete_reminder,
    mark_overdue,
    get_reminders_count,
    get_status_counts,
)
from notifier import show_notification, NotificationManager, show_popup


class ReminderApp:
    def __init__(self, root: tk.Tk):
        self.root = root

        # переменная фильтра статуса
        self.status_var = tk.StringVar(value="Все")

        # отображаемый виджет-таблица
        self.tree: Optional[ttk.Treeview] = None

        # соответствие item_id (Treeview) -> reminder_id (из БД)
        self.item_to_id: dict[str, int] = {}

        # менеджер уведомлений
        self.notifier_manager: Optional[NotificationManager] = None

        # поля ввода
        self.entry_title: Optional[tk.Entry] = None
        self.text_description: Optional[tk.Text] = None
        self.entry_datetime: Optional[tk.Entry] = None

        # статус‑бар
        self.status_label: Optional[ttk.Label] = None

    # --------------- публичные методы ---------------

    def setup_ui(self):
        """Инициализация главного окна и всех элементов интерфейса."""
        self.root.title("Напоминания")
        self.root.geometry("1000x600")

        # верхняя рамка для ввода
        frame_top = ttk.Frame(self.root, padding=10)
        frame_top.pack(fill="x")

        ttk.Label(frame_top, text="Заголовок:").grid(row=0, column=0, sticky="w")
        self.entry_title = ttk.Entry(frame_top)
        self.entry_title.grid(row=0, column=1, columnspan=3, sticky="we", padx=5)

        ttk.Label(frame_top, text="Описание:").grid(row=1, column=0, sticky="nw")
        self.text_description = tk.Text(frame_top, height=4, width=40)
        self.text_description.grid(row=1, column=1, columnspan=3, sticky="we", padx=5, pady=5)

        ttk.Label(frame_top, text="Дата и время (YYYY-MM-DD HH:MM:SS):").grid(
            row=2, column=0, columnspan=2, sticky="w"
        )
        self.entry_datetime = ttk.Entry(frame_top)
        self.entry_datetime.grid(row=2, column=2, columnspan=2, sticky="we", padx=5)

        frame_top.columnconfigure(1, weight=1)
        frame_top.columnconfigure(2, weight=1)
        frame_top.columnconfigure(3, weight=1)

        # Быстрое время + тест
        frame_quick = ttk.Frame(self.root, padding=(10, 0))
        frame_quick.pack(fill="x")

        ttk.Label(frame_quick, text="Быстрое время:").pack(side="left")

        ttk.Button(frame_quick, text="+1 мин", command=lambda: self.set_quick_time(1)).pack(side="left", padx=2)
        ttk.Button(frame_quick, text="+5 мин", command=lambda: self.set_quick_time(5)).pack(side="left", padx=2)
        ttk.Button(frame_quick, text="+15 мин", command=lambda: self.set_quick_time(15)).pack(side="left", padx=2)

        ttk.Button(frame_quick, text="Тест уведомления", command=self.test_notification).pack(side="right")

        # Фильтр статуса
        frame_filter = ttk.Frame(self.root, padding=(10, 10, 10, 0))
        frame_filter.pack(fill="x")

        ttk.Label(frame_filter, text="Фильтр по статусу:").pack(side="left")

        combo_status = ttk.Combobox(
            frame_filter,
            textvariable=self.status_var,
            values=["Все", "Ожидает", "Готово", "Отменено", "Просрочено"],
            state="readonly",
            width=12,
        )
        combo_status.pack(side="left", padx=5)
        combo_status.current(0)

        ttk.Button(frame_filter, text="Применить", command=self.refresh_reminders).pack(side="left", padx=5)

        # Таблица (Treeview) вместо Listbox
        frame_list = ttk.Frame(self.root, padding=10)
        frame_list.pack(fill="both", expand=True)

        columns = ("id", "title", "description", "trigger_at", "status", "created_at")

        self.tree = ttk.Treeview(
            frame_list,
            columns=columns,
            show="headings",  # показываем только заголовки колонок, без служебной #0
        )

        # Заголовки
        self.tree.heading("id", text="ID")
        self.tree.heading("title", text="Заголовок")
        self.tree.heading("description", text="Описание")
        self.tree.heading("trigger_at", text="Дата/Время")
        self.tree.heading("status", text="Статус")
        self.tree.heading("created_at", text="Создано")

        # Минимальная разметка по ширине
        self.tree.column("id", width=60, anchor="center")
        self.tree.column("title", width=200, anchor="w")
        self.tree.column("description", width=300, anchor="w")
        self.tree.column("trigger_at", width=140, anchor="center")
        self.tree.column("status", width=90, anchor="center")
        self.tree.column("created_at", width=140, anchor="center")

        self.tree.pack(side="left", fill="both", expand=True)

        scrollbar = ttk.Scrollbar(frame_list, orient="vertical", command=self.tree.yview)
        scrollbar.pack(side="right", fill="y")
        self.tree.configure(yscrollcommand=scrollbar.set)

        # двойной клик по строке
        self.tree.bind("<Double-Button-1>", self.on_double_click)

        # Кнопки действий
        frame_actions = ttk.Frame(self.root, padding=(10, 0, 10, 10))
        frame_actions.pack(fill="x")

        ttk.Button(frame_actions, text="Добавить", command=self.add_reminder).pack(side="left", padx=5)
        ttk.Button(
            frame_actions,
            text="Отметить как Готово",
            command=lambda: self.mark_as_done("Готово"),
        ).pack(side="left", padx=5)
        ttk.Button(
            frame_actions,
            text="Отменить",
            command=lambda: self.mark_as_done("Отменено"),
        ).pack(side="left", padx=5)
        ttk.Button(frame_actions, text="Удалить", command=self.delete_reminder).pack(side="right", padx=5)

        # Статус‑бар: общий счётчик + разбивка по статусам
        self.status_label = ttk.Label(
            self.root,
            text="Всего напоминаний: 0",
            anchor="w",
            relief="sunken",
        )
        self.status_label.pack(side="bottom", fill="x")

        # Закрытие
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # Инициализация данных
        mark_overdue()
        self.start_notifications()
        self.refresh_reminders()

    def run(self):
        self.root.mainloop()

    # --------------- внутренние методы ---------------

    def start_notifications(self):
        def popup_from_main_thread(title: str, message: str):
            self.root.after(0, lambda: show_popup(title, message))

        self.notifier_manager = NotificationManager(
            poll_interval=1.0,
            popup_callback=popup_from_main_thread,
        )
        self.notifier_manager.start()

    def update_status_bar(self):
        if self.status_label is None:
            return
        try:
            total = get_reminders_count()
            status_counts = get_status_counts()
        except Exception:
            total = 0
            status_counts = {"Ожидает": 0, "Готово": 0, "Отменено": 0, "Просрочено": 0}

        text = (
            f"Всего: {total} | "
            f"Ожидает: {status_counts.get('Ожидает', 0)} | "
            f"Готово: {status_counts.get('Готово', 0)} | "
            f"Просрочено: {status_counts.get('Просрочено', 0)} | "
            f"Отменено: {status_counts.get('Отменено', 0)}"
        )
        self.status_label.config(text=text)

    def test_notification(self):
        show_notification("Тест уведомления", "Это тестовое уведомление из напоминалки.")

    def set_quick_time(self, minutes: int):
        if self.entry_datetime is None:
            return
        dt = datetime.now() + timedelta(minutes=minutes)
        self.entry_datetime.delete(0, tk.END)
        self.entry_datetime.insert(0, dt.strftime("%Y-%m-%d %H:%M:%S"))

    def add_reminder(self):
        if not self.entry_title or not self.entry_datetime:
            return

        title = self.entry_title.get().strip()
        description = self.text_description.get("1.0", tk.END).strip() if self.text_description else ""
        dt_str = self.entry_datetime.get().strip()

        if not title or not dt_str:
            messagebox.showwarning("Ошибка", "Введите заголовок и дату/время.")
            return

        try:
            trigger_at = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            messagebox.showwarning("Ошибка", "Неверный формат даты/времени.")
            return

        add_reminder(title, description, trigger_at)
        self.refresh_reminders()

        if self.entry_title:
            self.entry_title.delete(0, tk.END)
        if self.text_description:
            self.text_description.delete("1.0", tk.END)

    def refresh_reminders(self):
        if self.tree is None:
            return

        # очищаем таблицу
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.item_to_id.clear()

        current_filter = self.status_var.get()

        if current_filter == "Все":
            rows = get_reminders(status=None)
        else:
            rows = get_reminders(status=current_filter)

        for r in rows:
            reminder_id, title, desc, trigger_at, status, created_at = r

            # немного укорачиваем описание для таблицы
            desc_short = (desc or "").replace("\n", " ")
            if len(desc_short) > 120:
                desc_short = desc_short[:117] + "..."

            values = (
                reminder_id,
                title,
                desc_short,
                trigger_at,
                status,
                created_at,
            )

            item_id = self.tree.insert("", tk.END, values=values)
            self.item_to_id[item_id] = reminder_id

        self.update_status_bar()

    def get_selected_reminder_id(self) -> Optional[int]:
        if self.tree is None:
            return None
        selection = self.tree.selection()
        if not selection:
            return None
        item_id = selection[0]
        return self.item_to_id.get(item_id)

    def mark_as_done(self, new_status: str):
        reminder_id = self.get_selected_reminder_id()
        if reminder_id is None:
            messagebox.showinfo("Выбор", "Выберите напоминание в таблице.")
            return

        update_status(reminder_id, new_status)
        self.refresh_reminders()

    def delete_reminder(self):
        reminder_id = self.get_selected_reminder_id()
        if reminder_id is None:
            messagebox.showinfo("Выбор", "Выберите напоминание в таблице.")
            return

        if not messagebox.askyesno("Подтверждение", "Удалить выбранное напоминание?"):
            return

        delete_reminder(reminder_id)
        self.refresh_reminders()

    def on_double_click(self, event):
        if self.tree is None:
            return
        reminder_id = self.get_selected_reminder_id()
        if reminder_id is None:
            return

        # ищем запись среди всех напоминаний
        for r in get_reminders(status=None):
            rid, title, desc, trigger_at, status, created_at = r
            if rid == reminder_id:
                details = (
                    f"ID: {rid}\n"
                    f"Заголовок: {title}\n\n"
                    f"Описание:\n{desc}\n\n"
                    f"Создано: {created_at}\n"
                    f"Дата/время: {trigger_at}\n"
                    f"Статус: {status}"
                )
                messagebox.showinfo("Детали напоминания", details)
                break

    def on_closing(self):
        if messagebox.askokcancel("Выход", "Вы уверены, что хотите выйти?"):
            if self.notifier_manager is not None:
                self.notifier_manager.stop()
            self.root.destroy()