"""Two local inference steps: plan catalog retrieval, then select an anchor."""
import json
import logging
from functools import lru_cache

import httpx

from src.search.characteristics import extract_requirements

logger = logging.getLogger(__name__)
client = None

TOOLS = {
    "бренд": "", "сервер": "сервер", "антивирус": "антивирус",
    "бэкап": "бэкап", "удалённый": "AnyDesk", "офис": "Microsoft Office",
    "ноутбук": "ноут для программиста", "видеосвязь": "МТС Линк",
    "PDF": "PDF редактор", "другое": None,
}


@lru_cache(maxsize=256)
def generate(instruction, data, choices=""):
    # Qwen3 ChatML in non-thinking mode. Escape special token delimiters.
    payload = data.replace("<", "＜")
    prompt = (f"<|im_start|>system\n{instruction}<|im_end|>\n"
              f"<|im_start|>user\n{payload}<|im_end|>\n"
              "<|im_start|>assistant\n<think>\n\n</think>\n\n")
    body = {"prompt": prompt, "temperature": 0, "n_predict": 32,
            "stop": ["<|im_end|>", "\n"], "cache_prompt": True}
    if choices:
        grammar = " | ".join(json.dumps(c, ensure_ascii=False) for c in choices)
        body.update(grammar="root ::= " + grammar, n_predict=12)
    response = client.post("/completion", json=body).raise_for_status().json()
    value = response["content"].strip()
    if not value or (choices and value not in choices):
        raise ValueError("Invalid local model output")
    return value


def plan(query):
    code = generate(
        "Определи категорию товара по запросу. бэкап = защита от потери данных, "
        "восстановление и копирование файлов. удалённый = управление ПК из дома. "
        "Выбери одно слово из списка: " + ", ".join(TOOLS), query, tuple(TOOLS))
    term = TOOLS[code]
    # Preserve short catalog identifiers, keyboard layout errors and vendor aliases.
    if len(query.split()) <= 2:
        return query
    text = query.lower()
    if "вирус" in text or "троян" in text:
        term = "антивирус"
    elif "видеозвон" in text or "видеоконферен" in text:
        term = "МТС Линк"
    elif "windows server" in text:
        return query
    if term is None:
        term = generate("Преобразуй задачу в поисковый запрос магазина IT. "
                        "Только 1-4 ключевых слова, сохрани название продукта. "
                        "Без объяснений, цен и выдуманных брендов.", query).strip('«»" .')
        if len(term.split()) > 6 or not term:
            return query
    if not term:
        return query
    req = extract_requirements(query)
    if req.get("platform"):
        term += " " + " ".join(sorted(req["platform"]))
    if req.get("term_months"):
        term += f" на {req['term_months']} мес."
    return term


def search(engine, query, limit):
    def lookup(text, select=None):
        return engine.search_full(text, top_k=limit, log=False, select_anchor=select)

    if client is None:
        return lookup(query), {"active": False}
    try:
        term = plan(query)
        info = {"active": True, "model": "Qwen3 1.7B", "lookup": term}

        def choose(rows):
            candidates = [r for r in rows[:8] if r.get("available")] or rows[:8]
            if len(candidates) < 2:
                return
            listing = "\n".join(f"{i}: {r['name'][:120]} ({r.get('price')} руб.)"
                                for i, r in enumerate(candidates, 1))
            answer = generate(
                "Какой товар лучше подходит покупателю? Предпочитай сам продукт услугам, "
                "дополнениям и продлениям. Верни только номер.",
                query + "\n" + listing, "12345678"[:len(candidates)])
            selected = candidates[int(answer) - 1]
            rows.remove(selected)
            rows.insert(0, selected)
            info["selected_id"] = selected["id"]

        out = lookup(term, choose)
        if term.casefold() != query.casefold():
            original = lookup(query)
            # Never trade a direct product hit for an unrelated rewrite.
            direct = any(r["role"] == "match" and (
                query.casefold() in r["name"].casefold() or
                (len(query.split()) <= 2 and (original["fixes"] or original["intent"])))
                         for r in original["results"])
            if direct or not any(r["role"] == "match" for r in out["results"]):
                info["lookup"] = query
                info.pop("selected_id", None)
                out = lookup(query, choose)
            else:
                out["corrected"] = query
                out["fixes"] = []
        return out, info
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        logger.warning("Local inference unavailable", exc_info=True)
        return lookup(query), {"active": False}
