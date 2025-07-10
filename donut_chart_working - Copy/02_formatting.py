import os
import json
import re
import xml.etree.ElementTree as ET
import argparse

# === Configuration ===
BASE_DIR = os.getcwd()
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
INPUT_JSON_PATH = os.path.join(OUTPUT_DIR, "tableau_extracted_data.json")
OUTPUT_JSON_PATH = os.path.join(OUTPUT_DIR, "cleaned_visuals_output.json")

# === Unwanted fields list ===
UNWANTED_FIELDS = [
    "federated.",
    "Latitude",
    "Longitude",
    "Measure Names",
    "Measure Values",
    "Geometry (generated)",
    "excel-direct"
]

# === Aggregation mapping ===
AGGREGATION_MAPPING = {
    "sum:": "Sum",
    "avg:": "Average",
    "ctd:": "Countd",
    "min:": "Min",
    "max:": "Max",
    "count:": "Count",
    "countd:": "Countd",
    "usr:": "AGG",
    "none:": "AGG"
}

# === Field cleaning & aggregation ===
def clean_and_extract_fields(field_str, tableau_data):
    if not field_str or not isinstance(field_str, str) or field_str.strip() == "":
        return None, []

    calculations_map = {
        k.strip("[]"): v.get("field_name", k)
        for k, v in tableau_data.get("calculations", {}).items()
    }

    cleaned_fields = []
    aggregations = []

    matches = re.findall(r"\[([^\[\]]+)\]", field_str)

    for match in matches:
        raw = match.strip()

        if any(unwanted.lower() in raw.lower() for unwanted in UNWANTED_FIELDS):
            continue

        parts = raw.split(":")
        if len(parts) == 3:
            agg_key, field_name, _ = parts
        elif len(parts) == 2:
            agg_key, field_name = parts
        else:
            field_name = raw
            agg_key = ""

        field_name = field_name.strip()
        if field_name.startswith("Calculation_") and field_name in calculations_map:
            field_name = calculations_map[field_name]

        if not field_name or field_name.lower() in ["none", "null", "qk"]:
            continue

        if field_name not in cleaned_fields:
            cleaned_fields.append(field_name)

        for agg_prefix, agg_name in AGGREGATION_MAPPING.items():
            if agg_key.lower() == agg_prefix.rstrip(":"):
                aggregations.append(f"{agg_name}({field_name})")
                break

    return ", ".join(cleaned_fields) if cleaned_fields else None, list(dict.fromkeys(aggregations))

# === Hierarchy extraction ===
def extract_hierarchy(field_value, tableau_data):
    hierarchy_levels = {
        "yr:": "Year", "qr:": "Quarter", "mn:": "Month", 
        "dy:": "Day", "week:": "Week", "tyr:": "Year"
    }

    if not field_value:
        return None

    calculations_map = {
        k.strip("[]"): v.get("field_name", k)
        for k, v in tableau_data.get("calculations", {}).items()
    }

    matches = re.findall(r"\[([^\[\]]+)\]", field_value)
    for match in matches:
        for key, level in hierarchy_levels.items():
            if key in match.lower():
                parts = match.split(":")
                field_name = parts[1].strip() if len(parts) > 1 else match.strip()

                if field_name.startswith("Calculation_") and field_name in calculations_map:
                    field_name = calculations_map[field_name]

                if any(unwanted.lower() in field_name.lower() for unwanted in UNWANTED_FIELDS):
                    return None

                return f"{level}({field_name})"

    return None

# === Donut chart extraction from TWB ===
def extract_donut_chart_sheets(twb_path):
    """
    Parse the .twb XML and return a set of worksheet names that use mark class 'Pie'.
    Also print all worksheet names and mark classes for debugging.
    """
    donut_sheets = set()
    all_worksheets = set()
    mark_classes_found = set()
    try:
        tree = ET.parse(twb_path)
        root = tree.getroot()
        # Try to find the namespace automatically
        ns = {}
        if '}' in root.tag:
            ns_uri = root.tag.split('}')[0].strip('{')
            ns = {'t': ns_uri}
        # Find all worksheet elements
        worksheet_path = './/t:worksheet' if ns else './/worksheet'
        for worksheet in root.findall(worksheet_path, ns):
            worksheet_name = worksheet.get('name')
            if worksheet_name:
                all_worksheets.add(worksheet_name)
            # Look for mark elements
            mark_path = './/t:mark' if ns else './/mark'
            for mark in worksheet.findall(mark_path, ns):
                mark_class = mark.get('class')
                if mark_class:
                    mark_classes_found.add(mark_class)
                if mark_class and mark_class.lower() == 'pie':
                    if worksheet_name:
                        donut_sheets.add(worksheet_name)
        print(f"[DEBUG] Worksheets found: {sorted(all_worksheets)}")
        print(f"[DEBUG] Mark classes found: {sorted(mark_classes_found)}")
        print(f"[DEBUG] Donut chart worksheets: {sorted(donut_sheets)}")
    except Exception as e:
        print(f"Error parsing TWB file: {e}")
    return donut_sheets

# === Visual processing ===
def remove_unwanted_fields(data, tableau_data):
    for visual in data.get("visuals", []):
        if visual.get("Type") != "Worksheet":
            continue

        visual.setdefault("Aggregation_row", None)
        visual.setdefault("Aggregation_columns", None)

        rows = visual.get("Rows")
        if rows:
            cleaned_row, aggs_row = clean_and_extract_fields(rows, tableau_data)
            visual["Rows"] = cleaned_row
            visual["Aggregation_row"] = aggs_row if aggs_row else None
            hierarchy = extract_hierarchy(rows, tableau_data)
            if hierarchy:
                visual["Hierarchy"] = hierarchy
        else:
            visual["Rows"] = None

        cols = visual.get("Columns")
        if cols:
            cleaned_col, aggs_col = clean_and_extract_fields(cols, tableau_data)
            visual["Columns"] = cleaned_col
            visual["Aggregation_columns"] = aggs_col if aggs_col else None
            if "Hierarchy" not in visual:
                hierarchy = extract_hierarchy(cols, tableau_data)
                if hierarchy:
                    visual["Hierarchy"] = hierarchy
        else:
            visual["Columns"] = None

        filters = visual.get("Filters")
        if filters:
            cleaned_filters, _ = clean_and_extract_fields(filters, tableau_data)
            visual["Filters"] = cleaned_filters
        else:
            visual["Filters"] = None

        # do same for legend
        legend = visual.get("Legend")
        if legend:
            cleaned_legend, _ = clean_and_extract_fields(legend, tableau_data)
            visual["Legend"] = cleaned_legend
        else:
            visual["Legend"] = None

    return data

# === Donut chart filter ===
def filter_donut_charts(data, donut_sheet_names):
    """
    Filter visuals to only those whose 'Source' matches a donut chart worksheet name (case-insensitive, stripped).
    """
    donut_visuals = []
    normalized_donut_names = {n.strip().lower() for n in donut_sheet_names}
    for visual in data.get("visuals", []):
        if visual.get("Type") == "Worksheet":
            source = visual.get("Source", "").strip().lower()
            if source in normalized_donut_names:
                donut_visuals.append(visual)
    if not donut_visuals:
        print("[DEBUG] No donut chart visuals matched. Available sources:", [v.get("Source") for v in data.get("visuals", [])])
        print("[DEBUG] Donut worksheet names:", list(normalized_donut_names))
    return donut_visuals

# === Output formatting ===
def format_visual(visual):
    # Use .get with defaults to avoid KeyError
    return {
        "Source": visual.get("Source", None),
        "title": visual.get("title", None),
        "chart_type": visual.get("chart_type", None),
        "Rows": visual.get("Rows", None),
        "Columns": visual.get("Columns", None),
        "Filters": visual.get("Filters", None),
        "Aggregation_row": visual.get("Aggregation_row", None),
        "Aggregation_columns": visual.get("Aggregation_columns", None),
        "Hierarchy": visual.get("Hierarchy", None),
        "Legend": visual.get("Legend", None)
    }

# === Run & Save ===
def main():
    parser = argparse.ArgumentParser(description="Clean Tableau visuals and extract donut charts.")
    parser.add_argument('--json', type=str, default=INPUT_JSON_PATH, help='Path to tableau_extracted_data.json')
    parser.add_argument('--twb', type=str, help='Path to Tableau .twb file')
    parser.add_argument('--output', type=str, default=OUTPUT_JSON_PATH, help='Path to output JSON file')
    args = parser.parse_args()

    # Prompt for twb if not provided
    twb_path = args.twb
    if not twb_path:
        twb_path = input('Please enter the path to the Tableau .twb file: ').strip()
    if not twb_path:
        raise ValueError('No .twb file path provided.')

    if not os.path.exists(args.json):
        raise FileNotFoundError(f"🚨 Input file not found: {args.json}")
    if not os.path.exists(twb_path):
        raise FileNotFoundError(f"🚨 TWB file not found: {twb_path}")

    with open(args.json) as f:
        tableau_data = json.load(f)

    cleaned = remove_unwanted_fields(tableau_data, tableau_data)
    donut_sheet_names = extract_donut_chart_sheets(twb_path)
    donut_visuals = filter_donut_charts(cleaned, donut_sheet_names)
    formatted_output = [format_visual(v) for v in donut_visuals]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(formatted_output, f, indent=4)
        print(f"✅ Cleaned donut chart visuals saved to: {args.output}")

if __name__ == "__main__":
    main()