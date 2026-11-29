#!/usr/bin/env python3
"""
Reminder App — простой планировщик напоминаний.
Выбираешь день → пишешь событие → получаешь напоминание.
"""

import json
import os
import sys
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
REMINDERS_FILE = DATA_DIR / "reminders.json"

def load_reminders():
    if REMINDERS_FILE.exists():
        with open(REMINDERS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_reminders(reminders):
    with open(REMINDERS_FILE, "w", encoding="utf-8") as f:
        json.dump(reminders, f, ensure_ascii=False, indent=2)

def parse_date(date_str):
    """Парсит дату в формате ДД.ММ, ДД.ММ.ГГГГ, или 'завтра', 'послезавтра'."""
    today = datetime.now().date()
    date_str = date_str.strip().lower()

    if date_str in ("сегодня", "today"):
        return today
    if date_str in ("завтра", "tomorrow"):
        return today + timedelta(days=1)
    if date_str in ("послезавтра", "day after tomorrow"):
        return today + timedelta(days=2)

    # ДД.ММ или ДД.ММ.ГГГГ
    for fmt in ("%d.%m", "%d.%m.%Y"):
        try:
            dt = datetime.strptime(date_str, fmt).date()
            if fmt == "%d.%m":
                dt = dt.replace(year=today.year)
                # если дата уже прошла в этом году — переносим на след. год
                if dt < today:
                    dt = dt.replace(year=today.year + 1)
            return dt
        except ValueError:
            continue

    raise ValueError(f"Непонятный формат даты: {date_str}. Используй ДД.ММ или 'завтра'")

def format_date(date_obj):
    return date_obj.strftime("%d.%m.%Y")

def add_reminder(date_str, message, time_str="09:00"):
    """Добавляет напоминание на указанную дату и время."""
    try:
        date_obj = parse_date(date_str)
    except ValueError as e:
        print(f"❌ {e}")
        return False

    # Парсим время
    try:
        hour, minute = map(int, time_str.split(":"))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
    except ValueError:
        print(f"❌ Неверное время: {time_str}. Формат ЧЧ:ММ (24ч)")
        return False

    reminder = {
        "id": f"rem_{int(datetime.now().timestamp() * 1000)}",
        "date": format_date(date_obj),
        "time": f"{hour:02d}:{minute:02d}",
        "message": message,
        "created": datetime.now().isoformat()
    }

    reminders = load_reminders()
    reminders.append(reminder)
    save_reminders(reminders)

    # Создаём cron-задачу
    schedule_cron(reminder)

    print(f"✅ Напоминание установлено на {reminder['date']} в {reminder['time']}: {message}")
    return True

def schedule_cron(reminder):
    """Добавляет запись в crontab для напоминания."""
    date_obj = datetime.strptime(reminder["date"], "%d.%m.%Y").date()
    hour, minute = map(int, reminder["time"].split(":"))

    # Cron: минута час день месяц *
    cron_line = f"{minute} {hour} {date_obj.day} {date_obj.month} * DISPLAY=:0 notify-send '🔔 Напоминание' '{reminder['message']}' 2>/dev/null || echo '🔔 {reminder['message']}'\n"

    # Читаем текущий crontab
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        current = result.stdout if result.returncode == 0 else ""
    except Exception:
        current = ""

    # Добавляем нашу запись с комментарием для идентификации
    tagged_line = f"# REMINDER:{reminder['id']}\n{cron_line}"
    new_crontab = current.rstrip() + "\n" + tagged_line + "\n"

    subprocess.run(["crontab", "-"], input=new_crontab, text=True)

def list_reminders():
    reminders = load_reminders()
    if not reminders:
        print("📭 Напоминаний нет.")
        return

    today = datetime.now().date()
    print("\n📋 Твои напоминания:")
    print("-" * 60)
    for r in sorted(reminders, key=lambda x: (x["date"], x["time"])):
        date_obj = datetime.strptime(r["date"], "%d.%m.%Y").date()
        status = "✅" if date_obj < today else "⏰"
        if date_obj == today:
            status = "🔥 СЕГОДНЯ"
        print(f"{status} {r['date']} {r['time']} — {r['message']}")
    print()

def remove_reminder(reminder_id):
    reminders = load_reminders()
    reminders = [r for r in reminders if r["id"] != reminder_id]
    save_reminders(reminders)

    # Удаляем из crontab
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        current = result.stdout if result.returncode == 0 else ""
    except Exception:
        current = ""

    lines = current.splitlines()
    new_lines = []
    skip_next = False
    for line in lines:
        if skip_next:
            skip_next = False
            continue
        if f"REMINDER:{reminder_id}" in line:
            skip_next = True  # пропускаем следующую строку (само правило)
            continue
        new_lines.append(line)

    subprocess.run(["crontab", "-"], input="\n".join(new_lines) + "\n", text=True)
    print(f"🗑️ Напоминание удалено.")

def interactive():
    print("🔔 Reminder App — простой планировщик")
    print("Команды: add, list, rm, quit")
    print()

    while True:
        try:
            cmd = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\n👋")
            break

        if cmd in ("q", "quit", "exit"):
            print("👋")
            break

        elif cmd in ("a", "add"):
            date_str = input("Дата (ДД.ММ, завтра, сегодня): ").strip()
            if not date_str:
                continue
            time_str = input("Время (ЧЧ:ММ, Enter=09:00): ").strip() or "09:00"
            message = input("Событие: ").strip()
            if message:
                add_reminder(date_str, message, time_str)
            else:
                print("❌ Пустое событие")

        elif cmd in ("l", "list", "ls"):
            list_reminders()

        elif cmd in ("r", "rm", "remove", "del"):
            reminders = load_reminders()
            if not reminders:
                print("📭 Нечего удалять.")
                continue
            list_reminders()
            try:
                idx = int(input("Номер для удаления: ")) - 1
                if 0 <= idx < len(reminders):
                    remove_reminder(reminders[idx]["id"])
                else:
                    print("❌ Неверный номер")
            except ValueError:
                print("❌ Введи номер")

        elif cmd in ("h", "help", "?"):
            print("""
Команды:
  add / a     — добавить напоминание
  list / l    — показать все
  rm / r      — удалить по номеру
  quit / q    — выйти
            """)
        else:
            print("❓ Неизвестная команда. help — справка")

def main():
    if len(sys.argv) < 2:
        interactive()
        return

    cmd = sys.argv[1]

    if cmd == "add":
        if len(sys.argv) < 4:
            print("Использование: reminder.py add <дата> <сообщение> [время]")
            print("Пример: reminder.py add завтра 'Купить молоко' 18:30")
            sys.exit(1)
        date_str = sys.argv[2]
        message = sys.argv[3]
        time_str = sys.argv[4] if len(sys.argv) > 4 else "09:00"
        add_reminder(date_str, message, time_str)

    elif cmd == "list":
        list_reminders()

    elif cmd == "rm":
        if len(sys.argv) < 3:
            print("Использование: reminder.py rm <id>")
            sys.exit(1)
        remove_reminder(sys.argv[2])

    else:
        print(f"Неизвестная команда: {cmd}")
        print("Доступные: add, list, rm")

if __name__ == "__main__":
    main()