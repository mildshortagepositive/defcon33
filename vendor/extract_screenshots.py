#!/usr/bin/env python3
"""
Script to process screenshots and convert them to tables for HTTP requests.
Uses the ollama Python module (as in extract.py) to read PNGs in extracted_screenshots/
and extract 3-item integer tuples and 3-item name tuples for metrics:
btunowned, psmunowned, domunowned, ipunowned, devunowned (and owned/total).
"""

import os
import sys
import zipfile
import shutil
import datetime
import re
import json
from typing import Dict, Any, Optional, Tuple, List

try:
    import ollama
except ImportError:
    ollama = None


def get_utc_date():
    """Get current date in UTC"""
    return datetime.datetime.now(datetime.timezone.utc).strftime("%m-%d-%Y, %H:%M:%S GMT")


OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2-vision")

EXTRACTED_SCREENSHOTS_DIR = "extracted_screenshots"
SCREENSHOT_DATA_PATH = "screenshot_data.txt"

# Map normalized group names (from images) to our metric keys (unowned, owned, total)
METRIC_GROUP_KEYS = {
    "bytetree": ("btunowned", "btowned", "bttotal"),
    "bt": ("btunowned", "btowned", "bttotal"),
    "psm": ("psmunowned", "psmowned", "psmtotal"),
    "ip": ("ipunowned", "ipowned", "iptotal"),
    "domain": ("domunowned", "domowned", "domtotal"),
    "dom": ("domunowned", "domowned", "domtotal"),
    "device": ("devunowned", "devowned", "devtotal"),
}

# Critical totals and domowned that must be non-zero for a valid run
CRITICAL_TOTAL_KEYS = ("iptotal", "bttotal", "psmtotal", "domtotal", "domowned", "devtotal")


def validate_metrics(metrics: Dict[str, Any]) -> None:
    """
    Validate that critical totals are non-zero and that psmtotal == psmunowned + psmowned.
    Raises ValueError if validation fails.
    """
    zero_totals = [k for k in CRITICAL_TOTAL_KEYS if int(metrics.get(k, 0) or 0) == 0]

    errors: List[str] = []
    if zero_totals:
        errors.append(f"critical totals are zero: {', '.join(sorted(zero_totals))}")

    try:
        psm_unowned = int(metrics.get("psmunowned", 0) or 0)
        psm_owned = int(metrics.get("psmowned", 0) or 0)
        psm_total = int(metrics.get("psmtotal", 0) or 0)
    except (TypeError, ValueError):
        errors.append("PSM values are not numeric")
    else:
        if psm_total != psm_unowned + psm_owned:
            errors.append(
                f"psmtotal ({psm_total}) != psmunowned + psmowned "
                f"({psm_unowned} + {psm_owned} = {psm_unowned + psm_owned})"
            )

    if errors:
        msg = "Error: one or more metric validation checks failed: " + "; ".join(errors)
        print(msg)
        raise ValueError(msg)


def _extract_json_from_content(content: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from model output that may contain prose + JSON."""
    if not content or not content.strip():
        return None
    candidates = re.findall(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", content)
    for raw in reversed(candidates):
        raw = raw.strip()
        if "values" not in raw and "field_name" not in raw:
            continue
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and ("values" in obj or "field_name" in obj):
                return obj
        except json.JSONDecodeError:
            continue
    return None


def _call_ollama_for_image(img_path: str) -> Optional[Dict[str, Any]]:
    """
    Call local Ollama vision model using the ollama Python module (see extract.py).
    Returns dict with field_name (str) and values (list of 3 numbers), or None.
    """
    if ollama is None:
        print("Error: ollama Python module not installed. pip install ollama")
        return None

    prompt = (
        "You are reading a security metrics dashboard screenshot.\n"
        "Task:\n"
        "- Identify the metric section title (e.g. ByteTree, PSM, IP, Domain, Device).\n"
        "- Extract UNOWNED, OWNED, and TOTAL as integers.\n"
        "Rules:\n"
        "- TOTAL must equal UNOWNED + OWNED.\n"
        "- If the UI only clearly shows two values, infer the missing one so the rule holds.\n"
        "- Do not output the same number for all three values.\n"
        "Return ONLY this JSON, no extra text:\n"
        '{"field_name": "first three words of section title lower case", "values": [unowned_int, owned_int, total_int]}'
    )

    try:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": prompt,
                    "images": [img_path],
                }
            ],
        )
        content = (response.get("message") or {}).get("content") or ""
        parsed = _extract_json_from_content(content)
        if not parsed:
            return None
        values = parsed.get("values")
        if not values or len(values) != 3:
            return None
        try:
            values = [int(float(v)) for v in values]
        except (ValueError, TypeError):
            return None
        name = (parsed.get("field_name") or "").strip().lower()
        if not name:
            return None
        return {"field_name": name, "values": values}
    except Exception as e:
        print(f"Error calling Ollama for {img_path}: {e}")
        return None


def _field_name_to_metric_keys(field_name: str) -> Optional[Tuple[str, str, str]]:
    """Map LLM field_name to (unowned_key, owned_key, total_key)."""
    words = re.findall(r"\w+", field_name)
    if not words:
        return None
    head = "_".join(words[:3]).lower()
    for prefix, keys in METRIC_GROUP_KEYS.items():
        if head.startswith(prefix) or prefix in head:
            return keys
    first = words[0].lower()
    if first in METRIC_GROUP_KEYS:
        return METRIC_GROUP_KEYS[first]
    # ByteTree variants (e.g. from screenshot_4.png): "byte tree entry", "security data"
    if "byte" in head and "tree" in head:
        return METRIC_GROUP_KEYS["bytetree"]
    if "security" in head or (first == "security" and len(words) > 1):
        return METRIC_GROUP_KEYS["bytetree"]
    return None


def extract_data_from_screenshots() -> Dict[str, Any]:
    """
    Iterate through extracted_screenshots/*.png, use ollama Python module to extract
    per-image: 3-item name tuple (field_name) and 3-item integer tuple (values).
    Map to metrics: btunowned, psmunowned, domunowned, ipunowned, devunowned (and owned/total).
    """
    data: Dict[str, Any] = {
        "btunowned": 0,
        "btowned": 0,
        "bttotal": 0,
        "psmunowned": 0,
        "psmowned": 0,
        "psmtotal": 0,
        "ipunowned": 0,
        "ipowned": 0,
        "iptotal": 0,
        "domunowned": 0,
        "domowned": 0,
        "domtotal": 0,
        "devunowned": 0,
        "devowned": 0,
        "devtotal": 0,
    }

    fallback = {k: 0 for k in data.keys()}

    screenshots_dir = EXTRACTED_SCREENSHOTS_DIR
    if not os.path.exists(screenshots_dir):
        print(f"Warning: {screenshots_dir} not found, using zero fallback data.")
        return fallback.copy()

    if ollama is None:
        print("Warning: ollama module not available, using zero fallback data.")
        return fallback.copy()

    png_files: List[str] = []
    for root, _dirs, files in os.walk(screenshots_dir):
        for filename in files:
            if not filename.lower().endswith(".png"):
                continue
            if filename.startswith("._"):
                continue
            png_files.append(os.path.join(root, filename))

    for path in sorted(png_files):
        result = _call_ollama_for_image(path)
        if not result:
            continue

        raw_name = (result.get("field_name") or "").strip().lower()
        values = result.get("values") or []
        if len(values) != 3:
            continue

        # 3-item integer tuple
        value_tuple: Tuple[int, int, int] = (int(values[0]), int(values[1]), int(values[2]))

        # Heuristic repair for common PSM failure modes: models often repeat the
        # same number across all three slots. Prefer a consistent triple.
        if "psm" in raw_name:
            unowned, owned, total = value_tuple
            if unowned == owned == total:
                owned = 0
                total = unowned
                value_tuple = (unowned, owned, total)
            elif total != unowned + owned:
                # If two values look plausible, force total to the sum.
                value_tuple = (unowned, owned, unowned + owned)
        # 3-item name tuple (first three words of field_name)
        name_words = re.findall(r"\w+", raw_name)[:3]
        name_tuple: Tuple[str, ...] = tuple(name_words) if len(name_words) == 3 else (raw_name, "", "")

        keys = _field_name_to_metric_keys(raw_name)
        if keys:
            k1, k2, k3 = keys
            data[k1], data[k2], data[k3] = value_tuple

        # Also store by normalized name for debugging / alternate use
        norm_name = "_".join(name_words).lower() if name_words else raw_name.replace(" ", "_")
        data[norm_name] = value_tuple

    for k, v in fallback.items():
        if k not in data or data[k] is None:
            data[k] = v

    return data


def _cleanup_outputs(*, extract_dir: str, screenshot_data_path: str) -> None:
    # Clean up before running: remove extracted_screenshots contents and screenshot_data.txt
    if os.path.exists(extract_dir):
        for name in os.listdir(extract_dir):
            path = os.path.join(extract_dir, name)
            try:
                if os.path.isfile(path):
                    os.remove(path)
                elif os.path.isdir(path):
                    shutil.rmtree(path)
            except OSError as e:
                print(f"Warning: could not remove {path}: {e}")
    if os.path.isfile(screenshot_data_path):
        try:
            os.remove(screenshot_data_path)
        except OSError as e:
            print(f"Warning: could not remove {screenshot_data_path}: {e}")


def _shorten_png_filenames(directory: str) -> None:
    """
    Find all PNGs under ``directory`` (including subdirectories like __MACOSX),
    move them into ``directory`` itself, and rename them to screenshot_N.png.
    """
    counter = 1

    # First, move/rename PNGs from any nested folders into the top-level directory.
    for root, _dirs, files in os.walk(directory):
        for fname in sorted(files):
            if not fname.lower().endswith(".png"):
                continue
            if fname.startswith("._"):
                continue
            old_path = os.path.join(root, fname)
            if not os.path.isfile(old_path):
                continue
            while True:
                new_name = f"screenshot_{counter}.png"
                new_path = os.path.join(directory, new_name)
                if not os.path.exists(new_path):
                    break
                counter += 1
            try:
                if old_path != new_path:
                    shutil.move(old_path, new_path)
            except OSError as e:
                print(f"Warning: could not rename {old_path} -> {new_path}: {e}")
            counter += 1

    # Optionally clean up macOS metadata directories if they were extracted.
    # We must also remove deleted entries from ``dirs`` so os.walk does not
    # try to descend into directories that no longer exist.
    for root, dirs, _files in os.walk(directory):
        for d in list(dirs):
            if d == "__MACOSX":
                macosx_path = os.path.join(root, d)
                try:
                    shutil.rmtree(macosx_path)
                except OSError as e:
                    print(f"Warning: could not remove {macosx_path}: {e}")
                else:
                    # Prevent os.walk from attempting to visit this directory.
                    dirs.remove(d)


def extract_metrics_from_zips(*, cleanup: bool) -> Dict[str, Any]:
    """
    Extract zips from files/ and file/ into extracted_screenshots/, run vision extraction,
    validate metrics, and save the raw metrics dict to SCREENSHOT_DATA_PATH.

    - cleanup=True: clears extracted_screenshots/ and SCREENSHOT_DATA_PATH before running.
    - cleanup=False: preserves existing files; still extracts any zips found.
    """
    extract_dir = EXTRACTED_SCREENSHOTS_DIR
    screenshot_data_path = SCREENSHOT_DATA_PATH

    if cleanup:
        _cleanup_outputs(extract_dir=extract_dir, screenshot_data_path=screenshot_data_path)

    # Ensure directory to extract screenshots exists
    os.makedirs(extract_dir, exist_ok=True)
    
    # Try to find the most recent zip file in files/ or file/ first, then fall back to legacy names
    zip_path = None
    zip_candidates: List[str] = []

    for search_dir in ("files", "file"):
        if not os.path.isdir(search_dir):
            continue
        for root, _dirs, files in os.walk(search_dir):
            for name in files:
                if not name.lower().endswith(".zip"):
                    continue
                zip_candidates.append(os.path.join(root, name))

    if zip_candidates:
        # Sort so that date-like names (e.g. 20260304.zip) pick the latest;
        # we will extract all, but record the latest for logging/legacy uses.
        zip_candidates.sort()
        # Extract all zip files we found into extract_dir
        for candidate in zip_candidates:
            try:
                print(f"Extracting screenshots from {candidate}")
                with zipfile.ZipFile(candidate, "r") as zip_ref:
                    zip_ref.extractall(extract_dir)
            except zipfile.BadZipFile:
                print(f"Error: {candidate} is not a valid zip file! Skipping.")
            except Exception as e:
                print(f"Error extracting zip file {candidate}: {e}. Skipping.")
        # Use the latest zip path for any downstream logic that expects a single zip_path
        zip_path = zip_candidates[-1]

    if zip_path is None:
        legacy_paths = [
            "files/20260302.zip",
            "20260302.zip",
            "files/2026-03-02.zip",
        ]
        for path in legacy_paths:
            if os.path.exists(path):
                zip_path = path
                break

    if zip_path is None:
        print("No zip file found in expected locations; extracted_screenshots is empty so no screenshots will be processed.")
    else:
        try:
            # When zip_path came from our recursive search above, the files have
            # already been extracted. For legacy single-zip workflows, extract now.
            if not os.listdir(extract_dir):
                print(f"Extracting screenshots from {zip_path}")
                with zipfile.ZipFile(zip_path, "r") as zip_ref:
                    zip_ref.extractall(extract_dir)
            print(f"Extracted screenshots to {extract_dir}")
            # After extraction, shorten PNG filenames
            _shorten_png_filenames(extract_dir)
        except zipfile.BadZipFile:
            print(f"Error: {zip_path} is not a valid zip file! Continuing with existing PNGs.")
        except Exception as e:
            print(f"Error extracting zip file: {e}. Continuing with existing PNGs.")
            _shorten_png_filenames(extract_dir)

    # If we didn't extract a zip but directory already had PNGs, still try renaming them
    if zip_path is None:
        _shorten_png_filenames(extract_dir)

    # Use LLM-based PNG parsing to build the metrics dictionary
    metrics = extract_data_from_screenshots()

    # Validate metrics using the same rules enforced for direct callers
    validate_metrics(metrics)

    # Persist raw metrics for later prod send (no vision required)
    with open(screenshot_data_path, "w") as f:
        json.dump(metrics, f, sort_keys=True)

    return metrics


def process_screenshots():
    """Process screenshots from zip (if present) and extracted_screenshots/*.png via LLM."""

    extract_dir = EXTRACTED_SCREENSHOTS_DIR
    screenshot_data_path = SCREENSHOT_DATA_PATH

    # Default legacy behavior: cleanup before run
    metrics = extract_metrics_from_zips(cleanup=True)

    # Format output using the metrics dictionary
    current_date = get_utc_date()
    header = "{:25} {:>10}".format("Metric", "Value")
    separator = "-" * 36

    output_lines = [
        f"Date (UTC-0): {current_date}",
        "",
        "### BYTETREE",
        header,
        separator,
        f"{'ByteTree Entry unowned':25}{metrics['btunowned']:<15}",
        f"{'ByteTree Entry owned':25}{metrics['btowned']:<15}",
        f"{'ByteTree Path Total':25}{metrics['bttotal']:<15}",
        "",
        "### PSM",
        header,
        separator,
        f"{'PSM unowned':25}{metrics['psmunowned']:<15}",
        f"{'PSM total':25}{metrics['psmtotal']:<15}",
        "",
        "### IP",
        header,
        separator,
        f"{'IP unowned':25}{metrics['ipunowned']:<15}",
        f"{'IP owned':25}{metrics['ipowned']:<15}",
        f"{'IP total':25}{metrics['iptotal']:<15}",
        "",
        "### DOMAIN",
        header,
        separator,
        f"{'Domain owned':25}{metrics['domowned']:<15}",
        f"{'Domain Total':25}{metrics['domtotal']:<15}",
        "",
        "### DEVICE",
        header,
        separator,
        f"{'Device unowned':25}{metrics['devunowned']:<15}",
        f"{'Device owned':25}{metrics['devowned']:<15}",
        f"{'Device total':25}{metrics['devtotal']:<15}",
        "",
    ]

    output = "\n".join(output_lines)

    # Print and persist the formatted output
    print("Formatted output for HTTP request:")
    print(output)
    output_path = screenshot_data_path
    with open(output_path, "w") as f:
        f.write(output)

    print(f"\nOutput saved to: {output_path}")
    return output

if __name__ == "__main__":
    try:
        result = process_screenshots()
        print("\n" + result)
    except ValueError:
        sys.exit(1)