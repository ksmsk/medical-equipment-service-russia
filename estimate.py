"""Preliminary annual maintenance estimate in RUB, one contract per address.

Usage: python estimate.py 18:2 10:0
Each argument is TOTAL_DEVICES:XRAY_DEVICES for a different address.
The X-ray count is a subset of the total. No network or third-party packages.
"""

import argparse
import json
from pathlib import Path
from typing import Dict


CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
RATES = CATALOG["rates"]["annual"]


def estimate(total: int, xray: int = 0) -> Dict[str, int]:
    """Return a cost breakdown for one address. Reject invalid counts."""
    if type(total) is not int or type(xray) is not int:
        raise TypeError("Количество оборудования должно быть целым числом.")
    if not RATES["min_devices"] <= total <= RATES["max_devices"]:
        raise ValueError(
            f"Укажите от {RATES['min_devices']} до {RATES['max_devices']} единиц "
            "на адрес. Для большего перечня запросите смету."
        )
    if not 0 <= xray <= total:
        raise ValueError("Число рентгеновских аппаратов должно быть от 0 до общего количества.")
    base = RATES["base_rub"]
    excess = max(total - RATES["included_devices"], 0) * RATES["extra_device_rub"]
    extra = 0
    if xray:
        extra = RATES["first_xray_rub"] + (xray - 1) * RATES["extra_xray_rub"]
    return {
        "devices": total,
        "xray_devices": xray,
        "base_rub": base,
        "additional_devices_rub": excess,
        "xray_surcharge_rub": extra,
        "annual_rub": base + excess + extra,
    }


def parse_address(value: str) -> Dict[str, int]:
    parts = value.split(":")
    if len(parts) != 2 or not all(p.isascii() and p.isdecimal() for p in parts):
        raise argparse.ArgumentTypeError("Формат для каждого адреса: ВСЕГО:РЕНТГЕН, например 18:2.")
    try:
        return estimate(int(parts[0]), int(parts[1]))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def main() -> None:
    parser = argparse.ArgumentParser(description="Годовой договор ТО с вызовом по заявке.")
    parser.add_argument(
        "addresses", nargs="+", type=parse_address, metavar="ВСЕГО:РЕНТГЕН",
        help="по одному аргументу на адрес, включая рентген в общем количестве",
    )
    sites = parser.parse_args().addresses
    result = {
        "as_of": CATALOG["as_of"],
        "currency": CATALOG["rates"]["currency"],
        "estimate_only": True,
        "site_count": len(sites),
        "sites": sites,
        "annual_rub": sum(site["annual_rub"] for site in sites),
        "excluded_ru": RATES["excluded_ru"],
        "source": RATES["source"],
    }
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
