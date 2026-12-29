"""Демонстрация обработки уведомления без авторизации и внешних запросов."""
from html import escape

def notification(chat_id, sender, name, text, *, owner, muted, title=None):
    if chat_id is None or chat_id in muted or sender == owner:
        return None
    lines = ["🔔 <b>Новое сообщение в MAX</b>"]
    if title:
        lines.append("👥 " + escape(title))
    lines.append("👤 " + escape(name))
    if text:
        lines.extend(["", escape(text)])
    return "\n".join(lines)

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    print(notification(1, 2, "Аня", "Макет готов!", owner=3, muted=set(), title="Команда"))
    assert notification(1, 2, "Аня", "", owner=2, muted=set()) is None
    assert notification(1, 2, "Аня", "", owner=4, muted={1}) is None

