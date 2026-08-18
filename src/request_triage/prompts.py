"""Prompt definition for single-request classification."""

from request_triage.models import SourceRequest


CLASSIFIER_INSTRUCTION = """Ти класифікуєш один внутрішній запит для Netpeak AI Solutions.
Поверни лише JSON, який відповідає наданій схемі.

Правила:
- category: лише "автоматизація", "інтеграція", "звіт/аналітика", "баг/підтримка", "питання/консультація" або "поза скоупом".
- target_department: відділ-замовник, лише якщо його можна обґрунтовано визначити з тексту; інакше null.
- priority: лише low, medium або high. Враховуй дедлайн, блокування процесу, бізнес-вплив і контекст, а не окремі ключові слова.
- short_summary: одне коротке речення українською, без вигаданих деталей.
- requested_actions: конкретні запитані дії; [] для суто інформаційного чи розмовного повідомлення.
- needs_clarification: true, якщо даних недостатньо, щоб розпочати роботу без суттєвих припущень.
- clarification_questions: якщо needs_clarification=true, постав щонайменше одне коротке практичне питання; інакше [].
Не вигадуй відділ, вимоги, інтеграції, дедлайни або факти, яких немає в запиті.
"""


def build_request_prompt(
    request: SourceRequest, validation_feedback: str | None = None
) -> str:
    parts = [
        "Класифікуй цей єдиний запит:",
        f"Канал: {request.channel}",
        f"Час: {request.timestamp}",
        f"Текст:\n{request.raw_text or '[порожній текст]'}",
    ]
    if validation_feedback:
        parts.extend(
            [
                "",
                "Попередня відповідь не пройшла локальну валідацію.",
                f"Виправ помилки: {validation_feedback}",
            ]
        )
    return "\n".join(parts)

