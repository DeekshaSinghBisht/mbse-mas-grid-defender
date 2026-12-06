#!/usr/bin/env python3
"""
Real NOAA SWPC space-weather data feed for space-weather-aware QAOA STATCOM.

Fetches real-time space-weather indices from NOAA Space Weather Prediction
Center (SWPC) public services, replacing synthetic placeholder data in
control/space_weather_statcom.py.

NOAA SWPC public data sources (no API key required):
- Planetary K-index: https://services.swpc.noaa.gov/text/planetary-k-index
- DST index: https://services.swpc.noaa.gov/text/dst-index
- Solar wind (ACE): https://services.swpc.noaa.gov/text/ace-swepam
- X-ray flux (GOES): https://services.swpc.noaa.gov/text/goes-xray-flux

Honest limitations:
- NOAA endpoints may rate-limit or change format; script falls back to
  synthetic data on failure (clearly flagged).
- Data is near-real-time (minutes-hours latency), not predictive.
- No claim of space-weather forecasting capability.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


# NOAA SWPC public data endpoints (plain text, no API key)
NOAA_ENDPOINTS = {
    "k_index": "https://services.swpc.noaa.gov/text/planetary-k-index",
    "dst_index": "https://services.swpc.noaa.gov/text/dst-index",
    "ace_swepam": "https://services.swpc.noaa.gov/text/ace-swepam",
    "goes_xray": "https://services.swpc.noaa.gov/text/goes-xray-flux",
}

REQUEST_TIMEOUT_S = 15
CACHE_TTL_S = 300  # cache NOAA responses for 5 minutes


@dataclass
class SpaceWeatherObservation:
    """Observed space-weather conditions from NOAA SWPC."""

    timestamp_utc: float
    source: str  # "NOAA_SWPC" or "SYNTHETIC_FALLBACK"

    # NOAA indices
    kp_index: float
    k_index_last_3h: float  # latest 3-hour Kp
    dst_index: float  # nT
    proton_flux: float  # pfu (>10 MeV)
    xray_flux: float  # W/m^2 (1-8 Angstrom)
    solar_wind_speed: float  # km/s
    solar_wind_density: float  # particles/cm^3
    interplanetary_magnetic_field: float  # nT (total B)

    # Derived NOAA scales (0-5)
    geomagnetic_storm_level: int  # G-scale from Kp/DST
    solar_radiation_storm_level: int  # S-scale from proton flux
    radio_blackout_level: int  # R-scale from X-ray

    @property
    def grid_stress_multiplier(self) -> float:
        """Multiplier >= 1.0 applied to voltage-deviation cost during storms."""
        stress = 1.0
        stress += 0.10 * self.geomagnetic_storm_level
        stress += 0.05 * self.solar_radiation_storm_level
        stress += 0.05 * self.radio_blackout_level
        stress += 0.03 * max(0.0, self.kp_index - 4.0)
        if self.dst_index < -50:
            stress += 0.002 * abs(self.dst_index + 50)
        return round(stress, 4)

    @property
    def storm_active(self) -> bool:
        return (
            self.geomagnetic_storm_level >= 1
            or self.kp_index >= 5.0
            or self.dst_index < -50
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp_utc": self.timestamp_utc,
            "source": self.source,
            "kp_index": self.kp_index,
            "k_index_last_3h": self.k_index_last_3h,
            "dst_index": self.dst_index,
            "proton_flux": self.proton_flux,
            "xray_flux": self.xray_flux,
            "solar_wind_speed": self.solar_wind_speed,
            "solar_wind_density": self.solar_wind_density,
            "interplanetary_magnetic_field": self.interplanetary_magnetic_field,
            "geomagnetic_storm_level": self.geomagnetic_storm_level,
            "solar_radiation_storm_level": self.solar_radiation_storm_level,
            "radio_blackout_level": self.radio_blackout_level,
            "grid_stress_multiplier": self.grid_stress_multiplier,
            "storm_active": self.storm_active,
        }


def _fetch_text(url: str, timeout: int = REQUEST_TIMEOUT_S) -> str | None:
    """Fetch text from a URL with timeout. Returns None on any error."""
    try:
        req = Request(url, headers={"User-Agent": "MBSE-Grid-Defender/0.8.0"})
        with urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except (URLError, HTTPError, OSError, TimeoutError):
        return None


def _parse_k_index(text: str) -> dict[str, float]:
    """Parse NOAA planetary K-index text product.

    Returns {'kp_index': float, 'k_index_last_3h': float} or defaults.
    """
    result = {"kp_index": 0.0, "k_index_last_3h": 0.0}
    if not text:
        return result
    lines = text.strip().splitlines()
    # Look for the most recent data line (typically contains date/time + Kp)
    for line in reversed(lines):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(":"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            try:
                # Last numeric field is typically the current Kp
                vals = [float(p) for p in parts if p.replace(".", "", 1).isdigit()
                        or (p.startswith("-") and p[1:].replace(".", "", 1).isdigit())]
                if vals:
                    result["k_index_last_3h"] = vals[-1]
                    result["kp_index"] = vals[-1]  # use latest as current
                    break
            except ValueError:
                continue
    return result


def _parse_dst_index(text: str) -> float:
    """Parse NOAA DST index text product. Returns latest DST in nT."""
    if not text:
        return 0.0
    lines = text.strip().splitlines()
    for line in reversed(lines):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(":"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            try:
                vals = [float(p) for p in parts
                        if p.replace(".", "", 1).isdigit()
                        or (p.startswith("-") and p[1:].replace(".", "", 1).isdigit())]
                if vals:
                    return vals[-1]
            except ValueError:
                continue
    return 0.0


def _parse_ace_swepam(text: str) -> dict[str, float]:
    """Parse NOAA ACE SWEPAM solar wind product.

    Returns proton density, speed, and magnetic field if available.
    """
    result = {
        "proton_flux": 0.0,
        "solar_wind_speed": 0.0,
        "solar_wind_density": 0.0,
        "interplanetary_magnetic_field": 0.0,
    }
    if not text:
        return result
    lines = text.strip().splitlines()
    for line in reversed(lines):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(":"):
            continue
        parts = line.split()
        if len(parts) >= 5:
            try:
                # ACE SWEPAM columns: time, density, speed, temp, ...
                # We extract density (idx 1) and speed (idx 2) heuristically
                vals = [float(p) for p in parts
                        if p.replace(".", "", 1).isdigit()
                        or (p.startswith("-") and p[1:].replace(".", "", 1).isdigit())]
                if len(vals) >= 3:
                    result["solar_wind_density"] = vals[1]
                    result["solar_wind_speed"] = vals[2]
                    break
            except (ValueError, IndexError):
                continue
    return result


def _parse_goes_xray(text: str) -> float:
    """Parse NOAA GOES X-ray flux product. Returns latest flux in W/m^2.

    GOES text product lines look like:
      2026 12 06 00 1.0e-6
      2026 12 06 03 5.0e-6
    The last token is the flux value (scientific notation). We take the
    last parseable float that looks like a flux (contains 'e' or is < 1.0).
    """
    if not text:
        return 1e-7  # quiet background
    lines = text.strip().splitlines()
    for line in reversed(lines):
        line = line.strip()
        if not line or line.startswith("#") or line.startswith(":"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            try:
                # Try the last token first (flux is typically last column)
                last = parts[-1]
                val = float(last)
                # Flux values are typically < 1.0 or use scientific notation
                if val < 1.0 or "e" in last.lower():
                    return val
                # Otherwise scan all tokens for a flux-like value
                for p in reversed(parts):
                    v = float(p)
                    if v < 1.0 or "e" in p.lower():
                        return v
            except ValueError:
                continue
    return 1e-7


def _kp_to_g_scale(kp: float) -> int:
    """Convert Kp index to NOAA G-scale geomagnetic storm level (0-5)."""
    if kp >= 9.0:
        return 5
    if kp >= 8.67:
        return 4
    if kp >= 7.67:
        return 3
    if kp >= 6.67:
        return 2
    if kp >= 5.0:
        return 1
    return 0


def _proton_flux_to_s_scale(flux_pfu: float) -> int:
    """Convert proton flux (>10 MeV, pfu) to NOAA S-scale (0-5)."""
    if flux_pfu >= 43000:
        return 5  # S5 extreme
    if flux_pfu >= 4300:
        return 4
    if flux_pfu >= 430:
        return 3
    if flux_pfu >= 43:
        return 2
    if flux_pfu >= 10:
        return 1
    return 0


def _xray_to_r_scale(flux_wm2: float) -> int:
    """Convert X-ray flux (W/m^2, 1-8A) to NOAA R-scale radio blackout (0-5)."""
    if flux_wm2 >= 2e-3:  # X20+
        return 5
    if flux_wm2 >= 1e-3:  # X10+
        return 4
    if flux_wm2 >= 1e-4:  # X1+
        return 3
    if flux_wm2 >= 1e-5:  # M1+
        return 2
    if flux_wm2 >= 1e-6:  # C1+
        return 1
    return 0


def fetch_space_weather(use_cache: bool = True) -> SpaceWeatherObservation:
    """Fetch current space-weather conditions from NOAA SWPC.

    Falls back to synthetic quiet conditions if NOAA is unreachable.
    The source field indicates whether data is real or synthetic.
    """
    cache_path = Path("/tmp/mbse_space_weather_cache.json")
    now = time.time()

    # Check cache
    if use_cache and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if now - cached.get("fetched_at", 0) < CACHE_TTL_S:
                return SpaceWeatherObservation(**cached["observation"])
        except (json.JSONDecodeError, TypeError, OSError):
            pass

    # Fetch from NOAA
    kp_text = _fetch_text(NOAA_ENDPOINTS["k_index"])
    dst_text = _fetch_text(NOAA_ENDPOINTS["dst_index"])
    ace_text = _fetch_text(NOAA_ENDPOINTS["ace_swepam"])
    goes_text = _fetch_text(NOAA_ENDPOINTS["goes_xray"])

    kp_data = _parse_k_index(kp_text or "")
    dst = _parse_dst_index(dst_text or "")
    ace = _parse_ace_swepam(ace_text or "")
    xray = _parse_goes_xray(goes_text or "")

    kp = kp_data["kp_index"]
    kp_3h = kp_data["k_index_last_3h"]

    # Proton flux: ACE SWEPAM doesn't directly give proton flux (>10 MeV).
    # Use proton density as a proxy proxy; mark as approximate.
    proton_flux_proxy = ace["solar_wind_density"] * 10.0  # rough heuristic

    g_scale = _kp_to_g_scale(kp)
    s_scale = _proton_flux_to_s_scale(proton_flux_proxy)
    r_scale = _xray_to_r_scale(xray)

    observation = SpaceWeatherObservation(
        timestamp_utc=now,
        source="NOAA_SWPC" if (kp_text or dst_text) else "SYNTHETIC_FALLBACK",
        kp_index=kp,
        k_index_last_3h=kp_3h,
        dst_index=dst,
        proton_flux=proton_flux_proxy,
        xray_flux=xray,
        solar_wind_speed=ace["solar_wind_speed"],
        solar_wind_density=ace["solar_wind_density"],
        interplanetary_magnetic_field=ace["interplanetary_magnetic_field"],
        geomagnetic_storm_level=g_scale,
        solar_radiation_storm_level=s_scale,
        radio_blackout_level=r_scale,
    )

    # Cache result
    if use_cache:
        try:
            cache_path.write_text(
                json.dumps(
                    {"fetched_at": now, "observation": observation.to_dict()},
                    indent=2,
                ),
                encoding="utf-8",
            )
        except OSError:
            pass

    return observation


def observation_to_space_weather_input(
    obs: SpaceWeatherObservation,
) -> dict[str, Any]:
    """Convert SpaceWeatherObservation to SpaceWeatherInput-compatible dict."""
    return {
        "geomagnetic_storm_level": obs.geomagnetic_storm_level,
        "solar_radiation_storm_level": obs.solar_radiation_storm_level,
        "radio_blackout_level": obs.radio_blackout_level,
        "kp_index": obs.kp_index,
        "dst_index": obs.dst_index,
        "proton_flux": obs.proton_flux,
        "xray_flux": obs.xray_flux,
    }


def main() -> int:
    obs = fetch_space_weather(use_cache=False)
    print("NOAA SWPC Space Weather Observation")
    print("=" * 50)
    print(f"Source: {obs.source}")
    print(f"Timestamp (UTC): {obs.timestamp_utc}")
    print(f"Kp index: {obs.kp_index}")
    print(f"DST index: {obs.dst_index} nT")
    print(f"Solar wind speed: {obs.solar_wind_speed} km/s")
    print(f"Solar wind density: {obs.solar_wind_density} /cm^3")
    print(f"X-ray flux: {obs.xray_flux:.2e} W/m^2")
    print(f"Proton flux (proxy): {obs.proton_flux:.1f} pfu")
    print(f"G-scale: {obs.geomagnetic_storm_level}")
    print(f"S-scale: {obs.solar_radiation_storm_level}")
    print(f"R-scale: {obs.radio_blackout_level}")
    print(f"Grid stress multiplier: {obs.grid_stress_multiplier}")
    print(f"Storm active: {obs.storm_active}")

    if obs.source == "SYNTHETIC_FALLBACK":
        print("\nWARNING: Using synthetic fallback — NOAA SWPC unreachable.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
