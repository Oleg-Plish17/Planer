#!/usr/bin/env python3
"""
CLI Планувальник справ.
Дозволяє додавати, видаляти, позначати виконаними та переглядати завдання на день.
Забезпечує перевірку на накладання часу, валідацію вводу та збереження у JSON.
"""

import argparse
import json
import os
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

# ==========================================
# 1. КОЛЬОРИ ТА ФОРМАТУВАННЯ ТЕРМІНАЛУ
# ==========================================
class ConsoleUI:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'

    @classmethod
    def print_error(cls, msg: str):
        print(f"{cls.RED}{cls.BOLD}❌ Помилка: {msg}{cls.ENDC}")

    @classmethod
    def print_success(cls, msg: str):
        print(f"{cls.GREEN}{cls.BOLD}✅ {msg}{cls.ENDC}")

    @classmethod
    def print_warning(cls, msg: str):
        print(f"{cls.YELLOW}{cls.BOLD}⚠️ {msg}{cls.ENDC}")


# ==========================================
# 2. МОДЕЛЬ ДАНИХ (Task)
# ==========================================
@dataclass
class Task:
    id: str
    title: str
    date: str           # Формат: YYYY-MM-DD
    start_time: str     # Формат: HH:MM
    duration_minutes: int
    is_done: bool = False

    @property
    def start_datetime(self) -> datetime:
        return datetime.strptime(f"{self.date} {self.start_time}", "%Y-%m-%d %H:%M")

    @property
    def end_datetime(self) -> datetime:
        return self.start_datetime + timedelta(minutes=self.duration_minutes)

    @property
    def end_time(self) -> str:
        return self.end_datetime.strftime("%H:%M")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "date": self.date,
            "start_time": self.start_time,
            "duration_minutes": self.duration_minutes,
            "is_done": self.is_done
        }

    @classmethod
    def from_dict(cls, data: dict) -> 'Task':
        return cls(
            id=data["id"],
            title=data["title"],
            date=data.get("date", datetime.today().strftime("%Y-%m-%d")),
            start_time=data["start_time"],
            duration_minutes=data["duration_minutes"],
            is_done=data.get("is_done", False)
        )


# ==========================================
# 3. ЗБЕРЕЖЕННЯ ДАНИХ (StorageManager)
# ==========================================
class StorageManager:
    def __init__(self, filename: str = "tasks.json"):
        self.filename = filename

    def load_tasks(self) -> List[Task]:
        if not os.path.exists(self.filename):
            return []
        try:
            with open(self.filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return [Task.from_dict(t) for t in data]
        except (json.JSONDecodeError, KeyError) as e:
            backup_name = f"{self.filename}.bak"
            os.rename(self.filename, backup_name)
            ConsoleUI.print_warning(f"Файл завдань пошкоджено. Створено бекап: {backup_name}")
            return []
        except Exception as e:
            ConsoleUI.print_error(f"Непередбачувана помилка при читанні: {e}")
            return []

    def save_tasks(self, tasks: List[Task]) -> None:
        try:
            with open(self.filename, 'w', encoding='utf-8') as f:
                json.dump([t.to_dict() for t in tasks], f, indent=4, ensure_ascii=False)
        except Exception as e:
            ConsoleUI.print_error(f"Помилка при збереженні файлу: {e}")


# ==========================================
# 4. БІЗНЕС-ЛОГІКА (TaskManager)
# ==========================================
class TaskManager:
    def __init__(self, storage: StorageManager):
        self.storage = storage
        self.tasks = self.storage.load_tasks()

    def _check_overlap(self, new_task: Task) -> Optional[Task]:
        """Перевіряє, чи перетинається нова задача з існуючими на цей же день."""
        daily_tasks = [t for t in self.tasks if t.date == new_task.date and t.id != new_task.id]
        
        for task in daily_tasks:
            if (new_task.start_datetime < task.end_datetime) and (task.start_datetime < new_task.end_datetime):
                return task
        return None

    def add_task(self, title: str, start_time: str, duration: int, date_str: str = None) -> None:
        if duration <= 0:
            raise ValueError("Тривалість має бути додатним числом (більше 0).")
        
        if not date_str:
            date_str = datetime.today().strftime("%Y-%m-%d")

        try:
            datetime.strptime(date_str, "%Y-%m-%d")
            datetime.strptime(start_time, "%H:%M")
        except ValueError:
            raise ValueError("Некоректний формат! Використовуйте YYYY-MM-DD для дати та HH:MM для часу.")

        task_id = str(uuid.uuid4())[:6]
        new_task = Task(
            id=task_id,
            title=title,
            date=date_str,
            start_time=start_time,
            duration_minutes=duration
        )

        overlap_task = self._check_overlap(new_task)
        if overlap_task:
            raise ValueError(
                f"Накладка часу! Заважає справа: '{overlap_task.title}' "
                f"({overlap_task.start_time} - {overlap_task.end_time})"
            )

        self.tasks.append(new_task)
        self.storage.save_tasks(self.tasks)
        ConsoleUI.print_success(f"Завдання '{title}' успішно додано! (ID: {task_id})")

    def list_tasks(self, date_str: str = None) -> None:
        if not date_str:
            date_str = datetime.today().strftime("%Y-%m-%d")

        daily_tasks = [t for t in self.tasks if t.date == date_str]
        daily_tasks.sort(key=lambda t: t.start_datetime)

        print(f"\n{ConsoleUI.BOLD}{ConsoleUI.CYAN}📅 Розклад на {date_str}{ConsoleUI.ENDC}")
        print("=" * 85)
        print(f"{'ID':<8} | {'Час':<13} | {'Тривалість':<10} | {'Статус':<12} | {'Назва справи'}")
        print("-" * 85)

        if not daily_tasks:
            print(f"{ConsoleUI.YELLOW}На цей день справ не заплановано. Відпочивайте! ☕{ConsoleUI.ENDC}")
            print("=" * 85 + "\n")
            return

        total_minutes = 0
        done_count = 0

        for t in daily_tasks:
            raw_status = "[✓] Виконано" if t.is_done else "[ ] В очік."
            colored_status = f"{ConsoleUI.GREEN}{raw_status}{ConsoleUI.ENDC}" if t.is_done else f"{ConsoleUI.YELLOW}{raw_status}{ConsoleUI.ENDC}"
            
            time_str = f"{t.start_time} - {t.end_time}"
            dur_str = f"{t.duration_minutes} хв"
            
            total_minutes += t.duration_minutes
            if t.is_done:
                done_count += 1
                
            status_padding = " " * max(0, 12 - len(raw_status))
            
            print(f"{t.id:<8} | {time_str:<13} | {dur_str:<10} | {colored_status}{status_padding} | {t.title}")

        print("=" * 85)
        
        h = total_minutes // 60
        m = total_minutes % 60
        total_time_str = f"{h} год {m} хв" if h > 0 else f"{m} хв"
        percent_done = (done_count / len(daily_tasks)) * 100

        print(f"{ConsoleUI.BOLD}📊 Статистика дня:{ConsoleUI.ENDC}")
        print(f"Заплановано часу: {ConsoleUI.BLUE}{total_time_str}{ConsoleUI.ENDC}")
        print(f"Виконано завдань: {ConsoleUI.GREEN}{percent_done:.1f}%{ConsoleUI.ENDC} ({done_count} з {len(daily_tasks)})\n")

    def mark_done(self, task_id: str) -> None:
        for task in self.tasks:
            if task.id == task_id:
                if task.is_done:
                    ConsoleUI.print_warning("Це завдання вже позначено як виконане.")
                    return
                task.is_done = True
                self.storage.save_tasks(self.tasks)
                ConsoleUI.print_success(f"Завдання '{task.title}' позначено як виконане!")
                return
        ConsoleUI.print_error(f"Завдання з ID '{task_id}' не знайдено.")

    def delete_task(self, task_id: str) -> None:
        initial_count = len(self.tasks)
        self.tasks = [t for t in self.tasks if t.id != task_id]
        
        if len(self.tasks) < initial_count:
            self.storage.save_tasks(self.tasks)
            ConsoleUI.print_success(f"Завдання з ID '{task_id}' успішно видалено.")
        else:
            ConsoleUI.print_error(f"Завдання з ID '{task_id}' не знайдено.")


# ==========================================
# 5. ІНТЕРАКТИВНЕ МЕНЮ ТА CLI ІНТЕРФЕЙС
# ==========================================
def interactive_menu(manager: TaskManager):
    """Інтерактивне меню для роботи з програмою без аргументів командного рядка."""
    while True:
        print(f"\n{ConsoleUI.BOLD}{ConsoleUI.CYAN}--- 📋 МЕНЮ ПЛАНУВАЛЬНИКА ---{ConsoleUI.ENDC}")
        print("1. 📅 Переглянути розклад справ")
        print("2. ➕ Додати нову справу")
        print("3. ✅ Позначити справу виконаною")
        print("4. ❌ Видалити справу")
        print("0. 🚪 Вийти з програми")
        print("-" * 30)

        choice = input("Обери дію (0-4): ").strip()

        if choice == "1":
            date_input = input("Вкажи дату (YYYY-MM-DD) або натисни Enter для сьогодні: ").strip()
            manager.list_tasks(date_str=date_input if date_input else None)

        elif choice == "2":
            try:
                title = input("Назва справи: ").strip()
                if not title:
                    ConsoleUI.print_error("Назва справи не може бути порожньою!")
                    continue
                
                start_time = input("Час початку (HH:MM, напр. 14:30): ").strip()
                duration = int(input("Тривалість у хвилинах (напр. 45): "))
                date_input = input("Дата (YYYY-MM-DD) або Enter для сьогодні: ").strip()

                manager.add_task(
                    title=title,
                    start_time=start_time,
                    duration=duration,
                    date_str=date_input if date_input else None
                )
            except ValueError as ve:
                ConsoleUI.print_error(str(ve))
            except Exception as e:
                ConsoleUI.print_error(f"Помилка вводу: {e}")

        elif choice == "3":
            task_id = input("Введіть ID справи для позначення виконаною: ").strip()
            if task_id:
                manager.mark_done(task_id)

        elif choice == "4":
            task_id = input("Введіть ID справи для видалення: ").strip()
            if task_id:
                manager.delete_task(task_id)

        elif choice == "0":
            print("Бувай! Успішного та продуктивного дня! 👋")
            break
        else:
            ConsoleUI.print_error("Некоректний вибір, спробуй ще раз (0-4).")


def main():
    parser = argparse.ArgumentParser(
        description="CLI Планувальник справ",
        formatter_class=argparse.RawTextHelpFormatter
    )
    subparsers = parser.add_subparsers(dest="command", help="Доступні команди")

    # Команда: add
    add_parser = subparsers.add_parser("add", help="Додати нову справу")
    add_parser.add_argument("title", type=str, help="Назва справи (в лапках, якщо кілька слів)")
    add_parser.add_argument("--start", required=True, type=str, help="Час початку у форматі HH:MM (напр., 14:30)")
    add_parser.add_argument("--duration", required=True, type=int, help="Тривалість у хвилинах")
    add_parser.add_argument("--date", type=str, help="Дата у форматі YYYY-MM-DD (за замовчуванням — сьогодні)")

    # Команда: list
    list_parser = subparsers.add_parser("list", help="Показати розклад")
    list_parser.add_argument("--date", type=str, help="Дата у форматі YYYY-MM-DD (за замовчуванням — сьогодні)")

    # Команда: done
    done_parser = subparsers.add_parser("done", help="Позначити справу як виконану")
    done_parser.add_argument("id", type=str, help="ID справи")

    # Команда: delete
    delete_parser = subparsers.add_parser("delete", help="Видалити справу")
    delete_parser.add_argument("id", type=str, help="ID справи")

    args = parser.parse_args()

    storage = StorageManager("tasks.json")
    manager = TaskManager(storage)

    try:
        # Якщо команди не передано (просто 'python main.py') — запускаємо інтерактивне меню
        if args.command is None:
            interactive_menu(manager)
        elif args.command == "add":
            manager.add_task(
                title=args.title, 
                start_time=args.start, 
                duration=args.duration, 
                date_str=args.date
            )
        elif args.command == "list":
            manager.list_tasks(date_str=args.date)
        elif args.command == "done":
            manager.mark_done(task_id=args.id)
        elif args.command == "delete":
            manager.delete_task(task_id=args.id)
    except ValueError as ve:
        ConsoleUI.print_error(str(ve))
    except Exception as e:
        ConsoleUI.print_error(f"Неочікувана помилка: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()