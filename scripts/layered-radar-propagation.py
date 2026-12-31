#!/usr/bin/env python3
"""Layered-medium radar propagation screening; not a satellite detection model.

The model sums one-way power attenuation in each homogeneous layer and
multiplies ideal normal-incidence interface power-transmission factors. It
reports Fresnel reflections at interfaces separately. It deliberately does
not solve coherent multiple reflections, rough interfaces, finite 3-D targets,
SAR imaging, satellite link budget, noise or clutter.
"""
from __future__ import annotations
import argparse
import json
import math
import sys

C_M_S = 299_792_458.0
EPSILON_0_F_M = 8.854_187_8128e-12

def positive(name, value, allow_zero=False):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{name} must be a finite number") from exc
    if not math.isfinite(value) or (value < 0 if allow_zero else value <= 0):
        raise ValueError(f"{name} must be {'non-negative' if allow_zero else 'positive'} and finite")
    return value

def medium_epsilon(epsilon_real, loss_tangent, conductivity_s_m, frequency_hz):
    er = positive("epsilon_real", epsilon_real)
    tand = positive("loss_tangent", loss_tangent, True)
    sigma = positive("conductivity_s_m", conductivity_s_m, True)
    freq = positive("frequency_hz", frequency_hz)
    try:
        eps_imag = er * tand + sigma / (2 * math.pi * freq * EPSILON_0_F_M)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("permittivity calculation exceeded numeric range") from exc
    if not math.isfinite(eps_imag):
        raise ValueError("permittivity calculation produced a non-finite value")
    return complex(er, -eps_imag)

def attenuation_db_m(frequency_hz, epsilon_complex):
    freq = positive("frequency_hz", frequency_hz)
    n = epsilon_complex ** 0.5
    alpha_np_m = (2 * math.pi * freq / C_M_S) * abs(n.imag)
    result = 8.685889638 * alpha_np_m
    if not math.isfinite(result):
        raise ValueError("attenuation calculation produced a non-finite value")
    return result

def fresnel_power_reflectivity(eps_a, eps_b):
    na, nb = eps_a ** 0.5, eps_b ** 0.5
    denom = na + nb
    if abs(denom) == 0:
        raise ValueError("Invalid interface impedance")
    value = abs((na - nb) / denom) ** 2
    if not math.isfinite(value):
        raise ValueError("Fresnel calculation produced a non-finite value")
    return min(1.0, max(0.0, value))

def simulate_stack(frequency_hz, layers, target_depth_m, target_epsilon_real=1.0,
                   target_loss_tangent=0.0):
    """Evaluate a target interface below a stack of sequential soil layers.

    Each layer dict requires thickness_m, epsilon_real, loss_tangent and may
    include conductivity_s_m. target_depth_m is measured from the top surface
    and must fall within the supplied stack. Interface transmission uses
    1-R (normal incidence, non-magnetic). This is an incoherent screening
    approximation; no phase or repeated internal reflections are modelled.
    """
    freq = positive("frequency_hz", frequency_hz)
    depth = positive("target_depth_m", target_depth_m)
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty list")
    parsed = []
    total_depth = 0.0
    for index, item in enumerate(layers):
        thickness = positive(f"layers[{index}].thickness_m", item["thickness_m"])
        eps = medium_epsilon(item["epsilon_real"], item["loss_tangent"],
                             item.get("conductivity_s_m", 0.0), freq)
        parsed.append({"thickness_m": thickness, "epsilon": eps,
                       "attenuation_db_m": attenuation_db_m(freq, eps),
                       "conductivity_s_m": positive(
                           f"layers[{index}].conductivity_s_m",
                           item.get("conductivity_s_m", 0.0), True)})
        total_depth += thickness
        if not math.isfinite(total_depth):
            raise ValueError("total layer thickness exceeded numeric range")
    if depth > total_depth + 1e-9:
        raise ValueError("target_depth_m exceeds total modelled layer thickness")

    traversed = []
    remaining = depth
    for index, layer in enumerate(parsed):
        distance = min(layer["thickness_m"], remaining)
        traversed.append((index, layer, distance))
        remaining -= distance
        if remaining <= 1e-9:
            break

    air = complex(1.0, 0.0)
    interface_rows = []
    log10_transmission_product = 0.0
    zero_transmission = False
    previous_eps = air
    for index, layer, distance in traversed:
        reflectivity = fresnel_power_reflectivity(previous_eps, layer["epsilon"])
        transmission = max(0.0, 1.0 - reflectivity)
        interface_rows.append({
            "interface": f"medium_{index}_top",
            "power_reflectivity": reflectivity,
            "power_transmission_approx": transmission
        })
        if transmission <= 0:
            zero_transmission = True
        else:
            log10_transmission_product += math.log10(transmission)
        previous_eps = layer["epsilon"]

    target_eps = medium_epsilon(target_epsilon_real, target_loss_tangent, 0.0, freq)
    target_reflectivity = fresnel_power_reflectivity(previous_eps, target_eps)
    target_transmission = max(0.0, 1.0 - target_reflectivity)
    one_way_loss = sum(layer["attenuation_db_m"] * distance
                       for _, layer, distance in traversed)
    round_trip_loss = 2.0 * one_way_loss
    if zero_transmission or target_reflectivity <= 0:
        relative_return_db = None
    else:
        relative_return_db = (
            20.0 * log10_transmission_product
            + 10.0 * math.log10(target_reflectivity)
            - round_trip_loss
        )
    if not math.isfinite(one_way_loss) or not math.isfinite(round_trip_loss):
        raise ValueError("path-loss calculation produced a non-finite value")
    if relative_return_db is not None and not math.isfinite(relative_return_db):
        raise ValueError("relative-return calculation produced a non-finite value")

    layer_rows = []
    for index, layer, distance in traversed:
        layer_rows.append({
            "layer_index": index,
            "traversed_thickness_m": distance,
            "epsilon_real": layer["epsilon"].real,
            "epsilon_imag_magnitude": abs(layer["epsilon"].imag),
            "conductivity_s_m": layer["conductivity_s_m"],
            "one_way_attenuation_db_m": layer["attenuation_db_m"],
            "one_way_layer_loss_db": layer["attenuation_db_m"] * distance
        })
    return {
        "frequency_hz": freq,
        "target_depth_m": depth,
        "modelled_stack_thickness_m": total_depth,
        "layers_traversed": layer_rows,
        "interfaces": interface_rows,
        "target_interface_power_reflectivity": target_reflectivity,
        "target_interface_power_transmission_approx": target_transmission,
        "one_way_material_path_loss_db": one_way_loss,
        "round_trip_material_path_loss_db": round_trip_loss,
        "idealized_relative_interface_return_db": relative_return_db,
        "scientific_status": "layered_incoherent_screening_not_satellite_echo_or_detection_probability",
        "limitations": [
            "normal incidence and non-magnetic media only",
            "no coherent phase or multiple internal reflections",
            "no roughness, lateral heterogeneity or finite cavity scattering",
            "no satellite radar equation, antenna, calibration, noise, clutter or SAR processing",
            "no moisture-to-permittivity conversion; dielectric parameters must be independently justified"
        ]
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="JSON file containing frequency_hz, layers and target_depth_m")
    parser.add_argument("--output", default="-")
    args = parser.parse_args()
    try:
        with open(args.input, encoding="utf-8") as handle:
            config = json.load(handle)
        result = simulate_stack(config["frequency_hz"], config["layers"],
                                config["target_depth_m"],
                                config.get("target_epsilon_real", 1.0),
                                config.get("target_loss_tangent", 0.0))
        encoded = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output == "-":
            print(encoded)
        else:
            with open(args.output, "w", encoding="utf-8") as handle:
                handle.write(encoded + "\n")
        return 0
    except (KeyError, TypeError, ValueError, OSError, json.JSONDecodeError,
            OverflowError, ZeroDivisionError, ArithmeticError) as exc:
        print(json.dumps({"status": "invalid_input", "error": str(exc)}), file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
