"""Motor único de descoberta autônoma do Nexus.

A interface e o cron chamam este módulo. Ele executa os três marketplaces em
paralelo, limita custo/latência, mantém falhas isoladas e entrega um ranking
único de anúncios reais.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from time import monotonic
from typing import Any

from hot_product_miner import DEFAULT_FALLBACK_TERMS, mine_best_products
from multi_marketplace_engine import MARKETPLACES, buscar_produtos_marketplace


@dataclass(frozen=True)
class ScanResult:
    products: list[dict[str, Any]]
    errors: list[str]
    source: str
    duration_ms: int
    marketplaces_ok: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "products": self.products,
            "errors": self.errors,
            "source": self.source,
            "duration_ms": self.duration_ms,
            "marketplaces_ok": self.marketplaces_ok,
            "count": len(self.products),
        }


def _int_env(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(os.getenv(name, str(default)))))
    except (TypeError, ValueError):
        return default


def scan_terms() -> list[str]:
    configured = os.getenv("NEXUS_SCAN_TERMS", "")
    terms = [item.strip() for item in configured.split("|") if item.strip()]
    return list(dict.fromkeys(terms + list(DEFAULT_FALLBACK_TERMS)))[:_int_env("NEXUS_MAX_TERMS", 5, 1, 10)]


def _key(item: dict[str, Any]) -> str:
    value = str(item.get("permalink") or item.get("product_source_url") or item.get("id") or item.get("title") or "")
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _scan_marketplace(marketplace: str, terms: list[str], per_marketplace: int) -> tuple[str, list[dict[str, Any]], str, list[str]]:
    products, source, errors = mine_best_products(
        marketplace,
        limit=per_marketplace,
        trend_terms=terms,
        search_fn=buscar_produtos_marketplace,
    )
    return marketplace, products, source, errors


def run_autonomous_scan(
    marketplaces: tuple[str, ...] = MARKETPLACES,
    *,
    limit: int | None = None,
    terms: list[str] | None = None,
) -> ScanResult:
    """Busca, pontua e consolida oportunidades sem consulta do usuário."""
    started = monotonic()
    chosen_terms = terms or scan_terms()
    total_limit = limit or _int_env("NEXUS_SCAN_LIMIT", 12, 3, 30)
    per_marketplace = max(1, min(10, (total_limit + len(marketplaces) - 1) // len(marketplaces)))
    workers = min(len(marketplaces), _int_env("NEXUS_SCAN_WORKERS", 3, 1, 3))
    products: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    ok: list[str] = []

    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="nexus-market") as pool:
        futures = {
            pool.submit(_scan_marketplace, marketplace, chosen_terms, per_marketplace): marketplace
            for marketplace in marketplaces
        }
        for future in as_completed(futures):
            marketplace = futures[future]
            try:
                name, rows, source, row_errors = future.result()
                ok.append(name)
                errors.extend(f"{name}: {error}" for error in row_errors)
                for item in rows:
                    key = _key(item)
                    if not key:
                        continue
                    previous = products.get(key)
                    if previous is None or item.get("heat", 0) > previous.get("heat", 0):
                        products[key] = item
            except Exception as exc:
                errors.append(f"{marketplace}: {exc}")

    ranked = sorted(
        products.values(),
        key=lambda item: (int(item.get("heat", 0)), bool(item.get("image_url")), bool(item.get("permalink"))),
        reverse=True,
    )
    duration_ms = int((monotonic() - started) * 1000)
    return ScanResult(ranked[:total_limit], errors[-20:], "triangulação autônoma", duration_ms, sorted(ok))


__all__ = ["ScanResult", "run_autonomous_scan", "scan_terms"]
