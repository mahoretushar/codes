import xml.etree.ElementTree as ET
from collections import defaultdict
import json
import re
import copy


twb_file_path = input("Enter TWB relative file path: ")
tree = ET.parse(twb_file_path)
root = tree.getroot()

pie_charts = []
encoding_results = []
merged_encodings = {}
final_output = []
aggregation_mapping = {
    "sum": "Sum",
    "avg": "Average",
    "ctd": "Countd",
    "min": "Min",
    "max": "Max",
    "count": "Count",
    "usr": "AGG",
    "none": None  # optionally exclude
}


# find all pie charts in the XML
for worksheet in root.findall(".//worksheet"):
    for mark in worksheet.findall(".//mark"):
        if mark.get('class') == 'Pie':
            pie_charts.append(worksheet.get('name'))

# Keep unique worksheet names with pie charts
pie_charts = list(set(pie_charts))


# Process each worksheet with pie charts
# Extract relevant information: source, rows, columns, filters, chart type, and encodings
# Store results in final_output
# Structure: {source, title, chart_type, rows, cols, filters, encodings}
for ws in root.iter("worksheet"):
    ws_name = ws.get("name")
    if ws_name not in pie_charts:
        continue

    table = ws.find(".//table")
    if table is None:
        continue

    # Source
    ds_deps = table.find(".//datasource")
    datasource = ds_deps.get("caption") if ds_deps is not None else None

    # Rows and Columns
    rows = table.findtext("rows", "").strip()
    cols = table.findtext("cols", "").strip()

    # Filters
    filters = []
    for f in table.findall(".//filter"):
        col = f.get("column")
        if col:
            filters.append(col)

    # Chart type and encodings across all panes
    encodings = defaultdict(set)
    chart_type = None

    for pane in table.findall(".//panes/pane"):
        # Get chart type once (first occurrence)
        if chart_type is None:
            mark = pane.find("mark")
            if mark is not None:
                chart_type = mark.get("class")

        # Encodings
        encs = pane.find("encodings")
        if encs is not None:
            for e in encs:
                etype = e.tag
                col = e.get("column")
                if col:
                    encodings[etype].add(col)

    # Convert encodings set to sorted list
    encodings_cleaned = {k: sorted(list(v)) for k, v in encodings.items()}

    final_output.append({
        "source": datasource if datasource else None,
        "worksheet_name": ws_name if ws_name else None,
        "chart_type": chart_type if chart_type else None,
        "rows": rows if rows else None,
        "cols": cols if cols else None,
        "filters": sorted(filters) if filters else None,
        "encodings": encodings_cleaned if encodings_cleaned else None
    })

# save in .json file this is to check the original output before cleaning
output_file_path = 'output/pie_chart_encodings.json'
with open(output_file_path, 'w') as f:
    json.dump(final_output, f, indent=4)


cleaned_output = []
for entry in final_output:
    cleaned = {}

    # 1. Clean "source"
    source = entry.get("source", "").strip() if entry.get("source", "") else None
    cleaned["source"] = source if source else None

    # 2. Clean "worksheet_name"
    worksheet_name = entry.get("worksheet_name", "").strip()
    cleaned["worksheet_name"] = worksheet_name if worksheet_name else None

    # 3. Clean "chart_type"
    chart_type = entry.get("chart_type", "")
    if chart_type:
        chart_type = chart_type.strip()
    cleaned["chart_type"] = chart_type if chart_type else None

    # 4. Clean rows and cols
    def clean_shelf_value(value):
        if not isinstance(value, str) or not value.strip():
            return None

        value = value.strip()
        if value.startswith("(") and value.endswith(")"):
            value = value[1:-1].strip()

        # Match pattern: [datasource].[field] — we want to keep only the second part
        matches = re.findall(r"\[[^\[\]]+\]\.\[([^\[\]]+)\]", value)

        return matches if matches else None

   
    cleaned["rows"] = clean_shelf_value(entry.get("rows", "")) if clean_shelf_value(entry.get("rows", "")) else None 
    cleaned["cols"] = clean_shelf_value(entry.get("cols", "")) if clean_shelf_value(entry.get("cols", "")) else None


    # 4.01
    def extract_field_with_aggregation(field_name):
        if not isinstance(field_name, str):
            return None, None

        parts = field_name.split(":")
        if len(parts) == 3:
            prefix, field, _ = parts
        elif len(parts) == 2:
            prefix, field = parts
        elif len(parts) == 1:
            prefix = ""
            field = parts[0]
        else:
            prefix = ""
            field = None

        core = field.strip() if field else None
        agg = f"{prefix.strip()}({core})" if prefix else None

        return core, agg

    # 4.1 Clean rows and columns again
    def extract_center_field_id(field_name):
        if not isinstance(field_name, str):
            return None

        parts = field_name.split(":")
        if len(parts) == 3:
            return parts[1].strip()
        elif len(parts) == 1:
            return parts[0].strip()
        else:
            # e.g., sum:Net_Sale_Amount:qk or other odd formats
            return parts[1].strip() if len(parts) > 1 else None
    
    rows_raw = cleaned.get("rows") or []
    cols_raw = cleaned.get("cols") or []

    rows_clean = []
    rows_agg = []

    cols_clean = []
    cols_agg = []

    for f in rows_raw:
        core, agg = extract_field_with_aggregation(f)
        if core:
            rows_clean.append(core)
        if agg:
            rows_agg.append(agg)

    for f in cols_raw:
        core, agg = extract_field_with_aggregation(f)
        if core:
            cols_clean.append(core)
        if agg:
            cols_agg.append(agg)

    cleaned["rows"] = list(set(rows_clean)) if rows_clean else None
    cleaned["cols"] = list(set(cols_clean)) if cols_clean else None

    cleaned["aggregation_rows"] = list(set(rows_agg)) if rows_agg else None
    cleaned["aggregation_cols"] = list(set(cols_agg)) if cols_agg else None

    # 5. Clean filters
    raw_filters = entry.get("filters", [])
    if raw_filters:
        cleaned["filters"] = [f.strip().replace('"', '') for f in raw_filters if f.strip()]
    else:
        cleaned["filters"] = None
    def extract_filter_field_list(filter_str):
        if not isinstance(filter_str, str):
            return None

        # First extract field portion: [datasource].[field]
        match = re.search(r"\[[^\[\]]+\]\.\[([^\[\]]+)\]", filter_str)
        if not match:
            return None

        field_name = match.group(1).strip()

        # Now extract content inside parentheses
        inner_match = re.search(r"\((.*?)\)", field_name)
        if inner_match:
            return inner_match.group(1).strip()

        return None


    filters_raw = cleaned.get("filters") or []
    cleaned["filters"] = [
        extract_filter_field_list(f) for f in filters_raw if extract_filter_field_list(f)
    ]

    # 6. Clean encodings
    raw_encs = entry.get("encodings", {})
    encodings_cleaned = {}

    for enc_type, fields in raw_encs.items():
        cleaned_fields = []
        for f in fields:
            f = f.strip()
            if f.startswith("[") and f.endswith("]"):
                f = f[1:]
            cleaned_fields.append(f)
        # Deduplicate just in case
        encodings_cleaned[enc_type] = sorted(set(cleaned_fields))

    cleaned["encodings"] = encodings_cleaned

    def extract_field_info(field_str):
        """
        Returns a tuple: (core_field, aggregation)
        """
        if not isinstance(field_str, str):
            return None, None

        # Normalize for missing brackets
        if "].[" in field_str and not field_str.startswith("["):
            field_str = "[" + field_str

        # Extract field part from [datasource].[field]
        match = re.search(r"\[[^\[\]]+\]\.\[([^\[\]]+)\]", field_str)
        if not match:
            return None, None

        full_ref = match.group(1).strip()

        # Try to split prefix:field:suffix
        parts = full_ref.split(":")
        if len(parts) == 3:
            prefix, field, suffix = parts
        elif len(parts) == 2:
            prefix, field = parts
            suffix = ""
        else:
            prefix = ""
            field = parts[0]
            suffix = ""

        # Aggregation only if prefix is a known aggregator
        if prefix in {"sum", "avg", "count", "min", "max"}:
            return field, f"{prefix}({field})"
        else:
            return field, None
        
    enc_raw = cleaned.get("encodings") or {}
    flat_encodings = []
    aggregation_encodings = []
    legend_fields = []

    for enc_type, values in enc_raw.items():
        
        for val in values:
            field, agg = extract_field_info(val)
            if field:
                flat_encodings.append(field)
            if agg:
                aggregation_encodings.append(agg)

            if enc_type == 'color':
                legend_fields.append(field)
                

    cleaned["encodings"] = list(set(flat_encodings))
    cleaned["aggregation_encodings"] = list(set(aggregation_encodings))
    cleaned["legends"] = list(set(legend_fields))

    cleaned_output.append(cleaned)


def map_aggregation_fields(agg_list):
    if not isinstance(agg_list, list):
        return None
    mapped = []
    for item in agg_list:
        if isinstance(item, str):
            item = item.strip()
            match = re.match(r"(\w+)\(([^()]+)\)", item)
            if match:
                prefix, field = match.groups()
                mapped_prefix = aggregation_mapping.get(prefix.strip())
                if mapped_prefix:
                    mapped.append(f"{mapped_prefix}({field.strip()})")
    return mapped if mapped else None

final_output_mapped = []

for entry in cleaned_output:
    new_entry = copy.deepcopy(entry)

    new_entry["aggregation_encodings"] = map_aggregation_fields(entry.get("aggregation_encodings"))
    new_entry["aggregation_cols"] = map_aggregation_fields(entry.get("aggregation_cols"))
    new_entry["aggregation_rows"] = map_aggregation_fields(entry.get("aggregation_rows"))

    final_output_mapped.append(new_entry)




# Step 1: Build metadata map from <datasource-dependencies>
worksheet_field_metadata = {}

def normalize_field_id(raw_name):
    match = re.search(r"\[?([^\[\]]+)\]?", raw_name or "")
    return match.group(1) if match else (raw_name or "").strip()

for ws in root.iter("worksheet"):
    raw_ws_name = ws.get("name", "")
    ws_name = raw_ws_name.strip()

    field_map = {}

    # ✅ Instead of .findall() — look for ALL <column> tags under worksheet
    for col in ws.iter("column"):
        raw_name = col.get("name")
        caption = col.get("caption")

        if raw_name and caption:
            field_id = normalize_field_id(raw_name)
            field_map[field_id] = caption

    worksheet_field_metadata[ws_name] = field_map




def extract_caption_wrapped(field_ref, field_map):
    """
    Handles formats like: 'sum(Calculation_123)', 'AGG(Calculation_456)', or plain 'Calculation_123'
    and returns the caption-mapped version, preserving wrapping function if any.
    """
    if not isinstance(field_ref, str):
        return field_ref

    # Pattern: func(Calculation_ID) or just Calculation_ID
    match = re.match(r"^(\w+)\(([^)]+)\)$", field_ref.strip())
    if match:
        func, field_id = match.groups()
        field_id = field_id.strip()
        caption = field_map.get(field_id, field_id)
        return f"{func}({caption})"
    else:
        # Check raw ID directly
        return field_map.get(field_ref.strip(), field_ref.strip())


def replace_all_field_ids_with_captions(cleaned_output, worksheet_field_metadata):
    updated_output = []

    # Keys that can contain list of fields (either plain or wrapped)
    keys_to_process = [
        "rows", "cols",
        "aggregation_rows", "aggregation_cols",
        "encodings", "aggregation_encodings",
        "legends"
    ]

    for entry in cleaned_output:
        ws_name = entry.get("worksheet_name", "").strip()
        field_map = worksheet_field_metadata.get(ws_name, {})

        updated_entry = dict(entry)  # shallow copy

        for key in keys_to_process:
            val = entry.get(key)

            if isinstance(val, list):
                updated_entry[key] = [extract_caption_wrapped(v, field_map) for v in val]
            elif isinstance(val, str):
                updated_entry[key] = extract_caption_wrapped(val, field_map)
            else:
                updated_entry[key] = val  # leave as is (e.g., None)

        updated_output.append(updated_entry)

    return updated_output


final_output_with_captions = replace_all_field_ids_with_captions(cleaned_output, worksheet_field_metadata)



output_file_path = 'output/donut_chart_with_encodings.json'
with open(output_file_path, 'w') as f:
    json.dump(final_output_with_captions, f, indent=4)

