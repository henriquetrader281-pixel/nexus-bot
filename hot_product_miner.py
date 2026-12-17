"""Mineração autônoma de oportunidades por triangulação.

Cruza três sinais independentes:
1. demanda: termos recentes do Google Trends/fallback comercial;
2. marketplace: anúncio real, preço, vendas/estoque quando disponíveis;
3. conversão: link e imagem do mesmo anúncio, além de adequação comercial.

O módulo não cria produtos nem links. Ele apenas pontua resultados reais
retornados pelo motor de marketplace.
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable

DEFAULT_FALLBACK_TERMS = (
    "organizador de cozinha",
    "power bank carregador portátil",
    "fone bluetooth",
    "luminária para monitor",
    "pistola de massagem muscular",
    "aspirador portátil",
    "liquidificador portátil",
)


def _number(value: Any) -> float | None:
    try:
        if value in (None, ""):
            return None
        return float(str(value).replace(".", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[a-záàâãéêíóôõúç0-9]{3,}", str(value).lower()))


def _score_product(item: dict[str, Any], term: str, trend_rank: int) -> tuple[float, dict[str, Any]]:
    title = str(item.get("title") or item.get("produto") or "").strip()
    demand = max(45.0, 100.0 - trend_rank * 7.0)
    term_tokens = _tokens(term)
    title_tokens = _tokens(title)
    relevance = min(1.0, len(term_tokens.intersection(title_tokens)) / max(1, len(term_tokens)))
    marketplace = 20.0
    sold = _number(item.get("sold_quantity"))
    available = _number(item.get("available_quantity"))
    if sold is not None:
        marketplace += min(15.0, math.log10(max(1.0, sold + 1.0)) * 5.0)
    elif available is not None and available > 0:
        marketplace += 3.0
    price = _number(item.get("price"))
    price_fit = 0.0
    if price is not None and 20 <= price <= 800:
        price_fit = 5.0
    conversion = 20.0
    if not item.get("permalink"):
        conversion -= 12.0
    if not item.get("image_url"):
        conversion -= 8.0
    score = round(min(100.0, demand * 0.42 + (marketplace + relevance * 10.0) * 0.33 + (conversion + price_fit) * 0.25), 1)
    evidence = {
        "demand_score": round(demand, 1),
        "marketplace_score": round(marketplace, 1),
        "conversion_score": round(conversion + price_fit, 1),
        "relevance": round(relevance, 2),
        "trend_rank": trend_rank + 1,
        "signal": term,
    }
    return score, evidence


def mine_best_products(
    marketplace: str,
    *,
    limit: int = 8,
    trend_terms: list[str] | None = None,
    search_fn: Callable[[str, str, int], list[dict[str, Any]]] | None = None,
) -> tuple[list[dict[str, Any]], str, list[str]]:
    """Busca e ranqueia produtos sem exigir uma consulta digitada pelo usuário."""
    if search_fn is None:
        from multi_marketplace_engine import buscar_produtos_marketplace
        search_fn = buscar_produtos_marketplace
    if trend_terms is None:
        from trends import obter_tendencias_comerciais
        trend_terms, source = obter_tendencias_comerciais(limit=12)
    else:
        source = "termos fornecidos pelo motor"
    terms = list(dict.fromkeys([str(term).strip() for term in trend_terms if str(term).strip()] + list(DEFAULT_FALLBACK_TERMS)))
    ranked: list[dict[str, Any]] = []
    errors: list[str] = []
    by_key: dict[str, dict[str, Any]] = {}
    for rank, term in enumerate(terms[:14]):
        try:
            results = search_fn(marketplace, term, 5)
        except Exception as exc:
            errors.append(f"{term}: {exc}")
            continue
        for item in results or []:
            key = str(item.get("id") or item.get("permalink") or item.get("title") or "").strip().lower()
            if not key:
                continue
            score, evidence = _score_product(item, term, rank)
            candidate = {
                **item,
                "marketplace": marketplace,
                "trend_term": term,
                "heat": int(round(score)),
                "calor": int(round(score)),
                "triangulation": evidence,
                "triangulation_label": "demanda + marketplace + conversão",
            }
            previous = by_key.get(key)
            if previous is None or candidate["heat"] > previous["heat"]:
                by_key[key] = candidate
    ranked = sorted(by_key.values(), key=lambda item: (item["heat"], bool(item.get("image_url"))), reverse=True)
    return ranked[:max(1, int(limit))], source, errors[-8:]


__all__ = ["DEFAULT_FALLBACK_TERMS", "mine_best_products"]
