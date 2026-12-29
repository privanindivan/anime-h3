"""Recalculate one historical benchmark from the shipped CSV. Standard library only.

Reports GPU time per usable second and an electricity estimate for a local card.
Pass --gpu-usd-per-hour to price the same GPU time at your own rental rate.
"""
import argparse
import csv
from decimal import Decimal
from pathlib import Path

DATA = Path(__file__).with_name("gpu_costs.csv")


def summarize(usd_per_kwh=Decimal("0.15"), watts=Decimal("350"), gpu_usd_per_hour=None, path=DATA):
    for value in (usd_per_kwh, watts):
        if not value.is_finite() or value <= 0:
            raise ValueError("Electricity price and wattage must be positive and finite")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        row, = [r for r in csv.DictReader(stream) if r["gpu"] == "RTX 3090 (24 GB)"]
    renders = int(row["renders"])
    passed = int(row["passed_tech_check"])
    seconds = Decimal(row["render_s"])
    raw = Decimal(row["raw_output_s"])
    usable = Decimal(row["usable_output_s"])
    if not (0 <= passed <= renders and renders > 0 and 0 < usable <= raw and seconds > 0):
        raise ValueError("Inconsistent counts or durations")
    per_usable_s = seconds / usable
    kwh_per_s = per_usable_s * watts / 1000 / 3600
    lines = [
        f"{row['gpu']} | {renders} renders",
        f"Technical pass rate   {passed}/{renders} ({passed/renders:.1%})",
        f"Usable runtime        {usable} of {raw} seconds ({usable/raw:.1%})",
        f"GPU time              {per_usable_s:.2f} s per usable second",
        f"Electricity           USD {kwh_per_s*usd_per_kwh:.4f} per usable second "
        f"(USD {usd_per_kwh}/kWh, {watts} W)",
    ]
    if gpu_usd_per_hour is not None:
        lines.append(f"Rental                USD {per_usable_s*gpu_usd_per_hour/3600:.4f} per usable second "
                     f"(USD {gpu_usd_per_hour}/GPU-hour)")
    lines.append("Excludes the card, startup, idle time, unrecorded interruptions, planning and editing.")
    return lines


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usd-per-kwh", type=Decimal, default=Decimal("0.15"))
    parser.add_argument("--watts", type=Decimal, default=Decimal("350"))
    parser.add_argument("--gpu-usd-per-hour", type=Decimal, default=None)
    args = parser.parse_args()
    for line in summarize(args.usd_per_kwh, args.watts, args.gpu_usd_per_hour):
        print(line)
