import subprocess
import threading
import time
from typing import Optional

import tkinter as tk
from tkinter import ttk

from db import get_due_reminders, update_status


def show_notification(title: str, message: str) -> bool:
    """
    Показать системное уведомление в macOS через osascript.
    Возвращает True, если команда отработала без ошибок.
    """
    script = f'display notification "{message}" with title "{title}"'
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            check=True,
            capture_output=True,
            text=True,
        )
        return result.returncode == 0
    except Exception:
        return False


def show_popup(title: str, message: str, timeout_ms: int = 30000):
    """
    Pop-up окно Tkinter поверх всех окон.
    Автоматически закрывается через timeout_ms миллисекунд.
    """
    popup = tk.Toplevel()
    popup.title(title)
    popup.attributes("-topmost", True)  # поверх всех окон [web:309][web:307]
    popup.geometry("400x200")

    popup.focus_force()

    frm = ttk.Frame(popup, padding=10)
    frm.pack(fill="both", expand=True)

    lbl_title = ttk.Label(frm, text=title, font=("Arial", 14, "bold"))
    lbl_title.pack(pady=(0, 10))

    lbl_msg = ttk.Label(frm, text=message, wraplength=360, justify="left")
    lbl_msg.pack(pady=(0, 10))

    btn_close = ttk.Button(frm, text="Закрыть", command=popup.destroy)
    btn_close.pack(pady=(10, 0))

    # автоматическое закрытие [web:301][web:312][web:314]
    popup.after(timeout_ms, popup.destroy)


class NotificationManager:
    def __init__(self, poll_interval: float = 1.0, popup_callback: Optional[callable] = None):
        """
        poll_interval — как часто проверять базу, в секундах.
        popup_callback — функция, которую нужно вызвать для показа pop-up (в главном потоке).
        """
        self.poll_interval = poll_interval
        self.popup_callback = popup_callback
        self._stop_flag = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Запускает фоновую проверку базы."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_flag = False
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        """Останавливает фоновую проверку."""
        self._stop_flag = True

    def _run_loop(self):
        """Основной цикл проверки напоминаний."""
        while not self._stop_flag:
            try:
                # получаем напоминания, которые уже должны сработать
                due = get_due_reminders(grace_seconds=60)
                print("DUE REMINDERS:", due)
                for r in due:
                    reminder_id, title, desc, trigger_at, status, created_at = r
                    print("SHOW REMINDER:", reminder_id, title, trigger_at)

                    text = desc or f"Напоминание на {trigger_at}"
                    ok = show_notification(title, text)
                    # если системное уведомление не сработало — pop-up через callback
                    if not ok and self.popup_callback is not None:
                        self.popup_callback(title, text)

                    update_status(reminder_id, "Готово")
            except Exception:
                pass

            time.sleep(self.poll_interval)