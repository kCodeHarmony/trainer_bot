"""Форматирование готового отчёта в стиле сообщений тренеру."""


def format_weight(w: float) -> str:
    """5.0 → '5', 5.5 → '5,5', 58.9 → '58,9'."""
    if w == int(w):
        return str(int(w))
    return f"{w:g}".replace('.', ',')


def format_report(exercises_with_sets) -> str:
    """Формирует отчёт точно как ты сейчас пишешь тренеру.

    exercises_with_sets — список упражнений, каждое с ключом 'sets'.
    """
    blocks = []
    for ex in exercises_with_sets:
        sets = ex.get('sets', [])
        lines = [f"{ex['position']}) {ex['name'].lower()}"]
        if not sets:
            lines.append("— (пропущено)")
        else:
            for s in sets:
                if s['is_bodyweight'] and s['weight'] == 0:
                    # Своим весом — только повторы
                    lines.append(f"{s['reps']}")
                else:
                    lines.append(f"{format_weight(s['weight'])}кг {s['reps']}")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
