import os
import json
import re
import xml.etree.ElementTree as ET
import argparse

# List of unwanted keywords/patterns (add more as needed)
UNWANTED_PATTERNS = [
    r"federated",
    r"\[none: ?\]", r"\[:qk\]", r"\[io:\]", r"qk", r"none", r"io:",
    r"Measure Names", r"Measure Values", r"Geometry \(generated\)",
    r"Latitude", r"Longitude"
]

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

def extract_id_maps_from_twb(twb_path):
    """
    Extracts mappings for Calculation_ and Clipboard_ IDs to their human-readable names from the .twb file.
    """
    calc_map = {}
    clipboard_map = {}
    try:
        tree = ET.parse(twb_path)
        root = tree.getroot()
        ns = {}
        if '}' in root.tag:
            ns_uri = root.tag.split('}')[0].strip('{')
            ns = {'t': ns_uri}
        # Calculation_ mapping from <column>
        column_path = './/t:column' if ns else './/column'
        for col in root.findall(column_path, ns):
            name = col.get('name')
            caption = col.get('caption')
            # Remove brackets if present in name
            if name and name.startswith('[') and name.endswith(']'):
                name_key = name[1:-1]
            else:
                name_key = name
            if name_key and name_key.startswith("Calculation_") and caption:
                calc_map[name_key] = caption
        # Clipboard_ mapping from <datasource>
        datasource_path = './/t:datasource' if ns else './/datasource'
        for ds in root.findall(datasource_path, ns):
            name = ds.get('name')
            caption = ds.get('caption')
            if name and name.startswith("Clipboard_") and caption:
                clipboard_map[name] = caption
    except Exception as e:
        print(f"[WARN] Could not extract calculations or clipboard names from TWB: {e}")
    return calc_map, clipboard_map

def replace_ids_with_captions(value, calc_map, clipboard_map):
    """
    Replace Calculation_... and Clipboard_... ids in a string with their human-readable names (caption).
    """
    if not isinstance(value, str):
        return value

    def repl(match):
        id_str = match.group(0)
        # Remove brackets if present
        lookup_id = id_str
        if lookup_id.startswith('[') and lookup_id.endswith(']'):
            lookup_id = lookup_id[1:-1]
        # Calculation_
        if lookup_id.startswith("Calculation_"):
            if lookup_id in calc_map:
                return calc_map[lookup_id]
            else:
                print(f"[WARN] Calculation ID {id_str} not found in TWB mapping.")
                return id_str
        # Clipboard_
        elif lookup_id.startswith("Clipboard_"):
            if lookup_id in clipboard_map:
                return clipboard_map[lookup_id]
            else:
                print(f"[WARN] Clipboard ID {id_str} not found in TWB mapping.")
                return id_str
        else:
            return id_str

    # Replace both Calculation_ and Clipboard_ ids (with or without brackets)
    return re.sub(r"\[?(Calculation_\w+|Clipboard_\w+)\]?", repl, value)

def contains_unwanted(value):
    """
    Returns True if the value contains any unwanted pattern.
    """
    if not isinstance(value, str):
        return False
    for pat in UNWANTED_PATTERNS:
        if re.search(pat, value, re.IGNORECASE):
            return True
    return False

def clean_visual_dict_keep_keys(d, calc_map, clipboard_map):
    """
    Recursively clean a visual dict:
    - Replace Calculation_... and Clipboard_... ids with names in values
    - If value is unwanted, set to None (but keep the key)
    """
    if isinstance(d, dict):
        new_d = {}
        for k, v in d.items():
            cleaned_v = clean_visual_dict_keep_keys(v, calc_map, clipboard_map)
            if isinstance(cleaned_v, str):
                # Only replace Calculation_... or Clipboard_... ids if present in the value
                if re.search(r"\[?(Calculation_\w+|Clipboard_\w+)\]?", cleaned_v):
                    cleaned_v = replace_ids_with_captions(cleaned_v, calc_map, clipboard_map)
                # Remove unwanted patterns
                if contains_unwanted(cleaned_v):
                    cleaned_v = None
            elif isinstance(cleaned_v, list):
                cleaned_v = [clean_visual_dict_keep_keys(item, calc_map, clipboard_map) for item in cleaned_v]
            elif isinstance(cleaned_v, dict):
                cleaned_v = clean_visual_dict_keep_keys(cleaned_v, calc_map, clipboard_map)
            new_d[k] = cleaned_v
        return new_d
    elif isinstance(d, list):
        return [clean_visual_dict_keep_keys(item, calc_map, clipboard_map) for item in d]
    elif isinstance(d, str):
        # Only replace Calculation_... or Clipboard_... ids if present in the value
        if re.search(r"\[?(Calculation_\w+|Clipboard_\w+)\]?", d):
            s = replace_ids_with_captions(d, calc_map, clipboard_map)
        else:
            s = d
        if contains_unwanted(s):
            return None
        return s
    else:
        return d




def main():
    parser = argparse.ArgumentParser(description="Final cleaning of Tableau visuals output.")
    parser.add_argument('--json', type=str, help='Path to cleaned_visuals_output.json')
    parser.add_argument('--twb', type=str, help='Path to Tableau .twb file')
    parser.add_argument('--output', type=str, default="final_cleaned_visuals_output.json", help='Path to output JSON file')
    args = parser.parse_args()

    # Prompt for json if not provided
    json_path = args.json
    if not json_path:
        json_path = input('Please enter the path to the cleaned visuals JSON file: ').strip()
    if not json_path:
        raise ValueError('No JSON file path provided.')

    # Prompt for twb if not provided
    twb_path = args.twb
    if not twb_path:
        twb_path = input('Please enter the path to the Tableau .twb file: ').strip()
    if not twb_path:
        raise ValueError('No .twb file path provided.')

    if not os.path.exists(json_path):
        raise FileNotFoundError(f"Input file not found: {json_path}")
    if not os.path.exists(twb_path):
        raise FileNotFoundError(f"TWB file not found: {twb_path}")

    # Load data
    data = load_json(json_path)
    # Extract calculation and clipboard maps
    calc_map, clipboard_map = extract_id_maps_from_twb(twb_path)
    print(f"[INFO] Calculation mapping found: {calc_map}")
    print(f"[INFO] Clipboard mapping found: {clipboard_map}")
    # Clean data
    try:
        if isinstance(data, list):
            cleaned = [clean_visual_dict_keep_keys(v, calc_map, clipboard_map) for v in data]
        elif isinstance(data, dict):
            cleaned = clean_visual_dict_keep_keys(data, calc_map, clipboard_map)
        else:
            raise ValueError("Input JSON must be a list or dict.")
    except Exception as e:
        print(f"[ERROR] Cleaning failed: {e}")
        raise

    # Save output
    try:
        save_json(cleaned, args.output)
        print(f"✅ Final cleaned visuals saved to: {args.output}")
    except Exception as e:
        print(f"[ERROR] Could not save output: {e}")





if __name__ == "__main__":
    main()