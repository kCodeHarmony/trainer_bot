"""Парсинг плана тренировки от тренера и ввода подхода от пользователя."""
import re


def looks_like_workout_plan(text: str) -> bool:
    """Эвристика: похоже ли сообщение на план тренировки."""
    if not text or len(text) < 50:
        return False
    matches = re.findall(r'(?m)^\s*\d+\)', text)
    return len(matches) >= 3


def parse_plan(text: str):
    """Разбивает текст плана на список упражнений.

    Возвращает список словарей: position, name, description, plan_hint.
    """
    pattern = re.compile(r'(?m)^[ \t]*(\d+)\)\s*')
    matches = list(pattern.finditer(text))
    if not matches:
        return []

    exercises = []
    for i, m in enumerate(matches):
        num = int(m.group(1))
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        content = text[start:end].strip()
        if not content:
            continue

        # Первая логическая строка содержит название и план сетов
        first_line = content.split('\n')[0].strip()

        # Пытаемся отделить название от плана сетов по " - " / " — " / " – "
        split = re.split(r'\s+[-—–]\s+', first_line, maxsplit=1)
        if len(split) == 2:
            name = split[0].strip()
            plan_hint = split[1].strip()
        else:
            # Нет тире — берём до первой точки (если есть), иначе всю строку
            m_dot = re.match(r'([^.]+)\.\s*(.*)', first_line)
            if m_dot:
                name = m_dot.group(1).strip()
                plan_hint = m_dot.group(2).strip()
            else:
                name = first_line
                plan_hint = ""

        # Убираем уточнения в скобках из названия (например, "(на скамье)")
        name_clean = re.sub(r'\s*\([^)]*\)\s*', ' ', name).strip()
        if name_clean:
            name = name_clean

        # Подрезаем хвост вроде ". Кружок", если он попал в plan_hint
        plan_hint = re.split(r'\s+(?:Кружок|кружок)', plan_hint, maxsplit=1)[0].strip()

        exercises.append({
            'position': num,
            'name': name[:120],
            'description': content[:2000],
            'plan_hint': plan_hint[:300],
        })
    return exercises


# Маркеры собственного веса
_BW_MARKERS = (
    'без веса', 'своим весом', 'свой вес', 'собственный вес',
    'свв', 'бв', 'b/w', 'bw',
)


def parse_set_input(text: str):
    """Парсит '70 6', '70x6', '70кг 6', '70 на 6', 'бв 12', '70,5 10', 'по 5 6'.

    Возвращает dict с ключами weight, reps, is_bodyweight, note.
    Если распарсить не удалось — None.
    """
    if not text:
        return None
    raw = text.strip()
    low = raw.lower()

    # is_bw — ищем как отдельное слово/фразу
    is_bw = False
    for m in _BW_MARKERS:
        # длинные фразы — substring; короткие маркеры — как отдельное слово
        if len(m) >= 4:
            if m in low:
                is_bw = True
                break
        else:
            if re.search(rf'(?<![а-яa-z]){re.escape(m)}(?![а-яa-z])', low):
                is_bw = True
                break

    raw_nums = re.findall(r'\d+(?:[.,]\d+)?', raw)
    nums = [float(n.replace(',', '.')) for n in raw_nums]
    if not nums:
        return None

    if is_bw:
        return {
            'weight': 0.0,
            'is_bodyweight': True,
            'reps': int(nums[0]),
            'note': raw,
        }

    if len(nums) == 1:
        # Одно число — скорее всего повторы упражнения с собственным весом
        return {
            'weight': 0.0,
            'is_bodyweight': True,
            'reps': int(nums[0]),
            'note': raw,
        }

    return {
        'weight': nums[0],
        'is_bodyweight': False,
        'reps': int(nums[1]),
        'note': raw,
    }
