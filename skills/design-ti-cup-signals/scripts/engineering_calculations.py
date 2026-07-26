#!/usr/bin/env python3
"""Deterministic engineering calculations for TI CUP signal design.

The script prints JSON to stdout and never creates files.
"""

from __future__ import annotations

import argparse
import json
import math


def positive(value: str) -> float:
    number = float(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("value must be positive")
    return number


def emit(operation: str, inputs: dict, result: dict) -> None:
    print(json.dumps(
        {"operation": operation, "inputs": inputs, "result": result},
        ensure_ascii=False,
        indent=2,
    ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)

    p = sub.add_parser("data-rate", help="Calculate raw and efficiency-adjusted data rate")
    p.add_argument("--sample-rate-hz", type=positive, required=True)
    p.add_argument("--channels", type=int, required=True)
    p.add_argument("--bits-per-sample", type=positive, required=True)
    p.add_argument("--efficiency", type=positive, default=1.0)

    p = sub.add_parser("timer", help="Calculate timer output/update frequency")
    p.add_argument("--clock-hz", type=positive, required=True)
    p.add_argument("--prescaler", type=int, required=True)
    p.add_argument("--period", type=int, required=True)

    p = sub.add_parser("fft", help="Calculate FFT bin resolution and frame duration")
    p.add_argument("--sample-rate-hz", type=positive, required=True)
    p.add_argument("--points", type=int, required=True)

    p = sub.add_parser("rc-cutoff", help="Calculate first-order RC cutoff")
    p.add_argument("--resistance-ohm", type=positive, required=True)
    p.add_argument("--capacitance-f", type=positive, required=True)

    p = sub.add_parser("db", help="Convert voltage ratio to dB or dB to voltage ratio")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--voltage-ratio", type=positive)
    group.add_argument("--db", type=float)

    p = sub.add_parser("buffer", help="Calculate sample-buffer memory")
    p.add_argument("--samples", type=int, required=True)
    p.add_argument("--channels", type=int, required=True)
    p.add_argument("--bytes-per-sample", type=positive, required=True)
    p.add_argument("--buffers", type=int, default=2)

    p = sub.add_parser(
        "rf-level",
        help="Convert dBm to voltage for a matched, purely resistive load",
    )
    p.add_argument("--input-dbm", type=float, required=True)
    p.add_argument("--gain-db", type=float, required=True)
    p.add_argument("--impedance-ohm", type=positive, default=50.0)
    p.add_argument(
        "--modulation-index",
        type=float,
        help="Optional AM modulation index in [0, 1]",
    )

    p = sub.add_parser(
        "weak-rf-chain",
        help="Close a weak-signal RF voltage path and quantify remaining gain",
    )
    p.add_argument("--input-dbm", type=float, required=True)
    p.add_argument("--impedance-ohm", type=positive, default=50.0)
    p.add_argument("--front-gain-db", type=float, required=True)
    p.add_argument(
        "--target-vrms", type=positive, action="append", required=True,
        help="Repeat for each downstream RMS-voltage target",
    )

    p = sub.add_parser(
        "power-conversion",
        help="Back-calculate converter input current and source margin",
    )
    p.add_argument("--output-voltage-v", type=positive, required=True)
    p.add_argument("--output-current-a", type=positive, required=True)
    p.add_argument("--efficiency", type=positive, required=True)
    p.add_argument("--input-voltage-v", type=positive, required=True)
    p.add_argument("--source-current-limit-a", type=positive)

    p = sub.add_parser(
        "audio-load", help="Calculate sine-wave power delivered to a resistive load"
    )
    p.add_argument("--voltage-vpp", type=positive, required=True)
    p.add_argument("--load-ohm", type=positive, required=True)

    args = parser.parse_args()
    data = vars(args)

    if args.operation == "data-rate":
        if args.channels < 1 or args.efficiency > 1:
            parser.error("channels must be >= 1 and efficiency must be in (0, 1]")
        raw = args.sample_rate_hz * args.channels * args.bits_per_sample
        emit(args.operation, data, {
            "raw_bit_per_s": raw,
            "raw_byte_per_s": raw / 8,
            "required_link_bit_per_s": raw / args.efficiency,
        })
    elif args.operation == "timer":
        if args.prescaler < 0 or args.period < 0:
            parser.error("prescaler and period must be >= 0")
        frequency = args.clock_hz / ((args.prescaler + 1) * (args.period + 1))
        emit(args.operation, data, {"frequency_hz": frequency, "period_s": 1 / frequency})
    elif args.operation == "fft":
        if args.points < 2:
            parser.error("points must be >= 2")
        emit(args.operation, data, {
            "bin_resolution_hz": args.sample_rate_hz / args.points,
            "frame_duration_s": args.points / args.sample_rate_hz,
        })
    elif args.operation == "rc-cutoff":
        cutoff = 1 / (2 * math.pi * args.resistance_ohm * args.capacitance_f)
        emit(args.operation, data, {"cutoff_hz": cutoff})
    elif args.operation == "db":
        if args.voltage_ratio is not None:
            emit(args.operation, data, {"db": 20 * math.log10(args.voltage_ratio)})
        else:
            emit(args.operation, data, {"voltage_ratio": 10 ** (args.db / 20)})
    elif args.operation == "buffer":
        if min(args.samples, args.channels, args.buffers) < 1:
            parser.error("samples, channels and buffers must be >= 1")
        total = args.samples * args.channels * args.bytes_per_sample * args.buffers
        emit(args.operation, data, {"bytes": total, "kib": total / 1024})
    elif args.operation == "rf-level":
        if args.modulation_index is not None and not 0 <= args.modulation_index <= 1:
            parser.error("modulation-index must be in [0, 1]")
        output_dbm = args.input_dbm + args.gain_db
        output_watt = 10 ** ((output_dbm - 30) / 10)
        vrms = math.sqrt(output_watt * args.impedance_ohm)
        vpp = 2 * math.sqrt(2) * vrms
        result = {
            "output_dbm": output_dbm,
            "output_watt": output_watt,
            "output_vrms": vrms,
            "output_vpp": vpp,
        }
        if args.modulation_index is not None:
            result["am_envelope_variation_vpp"] = vpp * args.modulation_index
        emit(args.operation, data, result)
    elif args.operation == "weak-rf-chain":
        input_watt = 10 ** ((args.input_dbm - 30) / 10)
        input_vrms = math.sqrt(input_watt * args.impedance_ohm)
        stage_dbm = args.input_dbm + args.front_gain_db
        stage_vrms = input_vrms * 10 ** (args.front_gain_db / 20)
        targets = [{
            "target_vrms": target,
            "required_total_gain_db": 20 * math.log10(target / input_vrms),
            "remaining_gain_db": max(0.0, 20 * math.log10(target / stage_vrms)),
        } for target in args.target_vrms]
        emit(args.operation, data, {
            "input_vrms": input_vrms,
            "after_front_gain_dbm": stage_dbm,
            "after_front_gain_vrms": stage_vrms,
            "targets": targets,
        })
    elif args.operation == "power-conversion":
        if args.efficiency > 1:
            parser.error("efficiency must be in (0, 1]")
        output_power = args.output_voltage_v * args.output_current_a
        input_power = output_power / args.efficiency
        input_current = input_power / args.input_voltage_v
        result = {
            "output_power_w": output_power,
            "input_power_w": input_power,
            "input_current_a": input_current,
        }
        if args.source_current_limit_a is not None:
            result["source_current_margin_percent"] = (
                (args.source_current_limit_a - input_current)
                / args.source_current_limit_a * 100
            )
        emit(args.operation, data, result)
    elif args.operation == "audio-load":
        vrms = args.voltage_vpp / (2 * math.sqrt(2))
        emit(args.operation, data, {
            "voltage_vrms": vrms,
            "power_w": vrms * vrms / args.load_ohm,
            "power_mw": vrms * vrms / args.load_ohm * 1000,
        })


if __name__ == "__main__":
    main()
