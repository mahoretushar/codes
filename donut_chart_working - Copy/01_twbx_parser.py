import os
import zipfile
import xml.etree.ElementTree as ET
import pandas as pd
import json
import re

def extract_twbx(twbx_file_path, extract_path):
    """Unzips a .twbx file to access the .twb file inside."""
    with zipfile.ZipFile(twbx_file_path, 'r') as zip_ref:
        zip_ref.extractall(extract_path)
    for file in os.listdir(extract_path):
        if file.endswith('.twb'):
            return os.path.join(extract_path, file)
    return None

def save_to_output_folder(data, file_name, output_folder):
    """Save data to a JSON file in the output folder."""
    os.makedirs(output_folder, exist_ok=True)
    file_path = os.path.join(output_folder, file_name)
    with open(file_path, 'w') as file:
        json.dump(data, file, indent=4)
    print(f"Saved: {file_path}")
    return file_path

def extract_table_id_to_caption_mapping(root):
    """
    Builds a mapping from internal object IDs (like Sales!data_XXXXX)
    to human-readable table captions (like Sales_data).
    """
    table_mapping = {}
    objects = root.findall(".//object")
    for obj in objects:
        obj_id = obj.get("id")
        caption = obj.get("caption")
        if obj_id and caption:
            table_mapping[obj_id] = caption
    return table_mapping

def build_column_to_table_mapping(root):
    column_table_map = {}
    cols_section = root.find(".//cols")
    if cols_section is not None:
        for mapping in cols_section.findall("map"):
            key = mapping.get('key')  # [Profit]
            value = mapping.get('value')  # [Orders_XXXX].[Profit]
            if key and value:
                table_match = re.search(r'\[([^\]]+)\]\.', value)
                if table_match:
                    table_id = table_match.group(1)
                    column_table_map[key] = table_id
    return column_table_map


def extract_calculations_and_references(root, data_source_mapping):
    calculations_mapping = {}
    usage_mapping = []

    table_id_to_caption = extract_table_id_to_caption_mapping(root)
    column_to_table_map = build_column_to_table_mapping(root)

    datasources = root.findall('.//datasource')
    datasource_to_table_id = {}
    for datasource in datasources:
        ds_name = datasource.get('name')
        relations = datasource.findall(".//relation")
        for rel in relations:
            rel_name = rel.get("name")
            if rel_name:
                datasource_to_table_id[ds_name] = rel_name

    for datasource in datasources:
        ds_name = datasource.get('name')
        columns = datasource.findall('.//column')

        for column in columns:
            field_name = column.get('caption') or column.get('name')
            tableau_generated_name = column.get('name')
            calculation = column.find('.//calculation')
            formula = calculation.get('formula') if calculation is not None else None

            if calculation is not None and formula and not re.fullmatch(r'"[^"]+"', formula.strip()):
                sanitized_formula = re.sub(r'"[^"]*"', '', formula)
                field_refs = re.findall(r'\[([^\]]+)\]', sanitized_formula)

                # Fallback if table can't be inferred
                internal_table_id = datasource_to_table_id.get(ds_name)
                clean_table_name = table_id_to_caption.get(internal_table_id, internal_table_id)

                # Try to assign based on referenced fields
                for field in field_refs:
                    if f'[{field}]' in column_to_table_map:
                        candidate_table_id = column_to_table_map[f'[{field}]']
                        clean_table_name = table_id_to_caption.get(candidate_table_id, candidate_table_id)
                        break

                calculations_mapping[tableau_generated_name] = {
                    'field_name': field_name,
                    'formula': formula,
                    'data_source': data_source_mapping.get(ds_name, ds_name),
                    'table': clean_table_name
                }


    worksheets = root.findall('.//worksheet')
    for worksheet in worksheets:
        ws_name = worksheet.get('name')
        columns_in_use = worksheet.findall('.//column')
        for col in columns_in_use:
            col_name = col.get('name')
            if col_name in calculations_mapping:
                usage_mapping.append({
                    'worksheet': ws_name,
                    'calculation': col_name,
                    'field_name': calculations_mapping[col_name]['field_name'],
                    'data_source': calculations_mapping[col_name]['data_source'],
                    'table': calculations_mapping[col_name]['table']
                })

    return calculations_mapping, usage_mapping

def extract_references_and_links(root):
    reference_data = []
    data_source_mapping = {}

    # Extract references to external files, data connections, and cross-file relationships
    datasources = root.findall('.//datasource')
    for datasource in datasources:
        ds_name = datasource.get('name')
        ds_caption = datasource.get('caption') or ds_name

        connections = datasource.findall('.//connection')
        for connection in connections:
            db_class = connection.get('class')
            db_name = connection.get('dbname') or connection.get('server') or 'N/A'
            ext_ref = connection.get('filename')  # Reference to external files (e.g., tde, hyper)

            if ext_ref:
                csv_name = os.path.splitext(os.path.basename(ext_ref))[0]
                data_source_mapping[ds_name] = csv_name  # Map data source ID to CSV name
                reference_data.append({
                    'Data Source': ds_caption,
                    'Connection Type': db_class,
                    'Database Name': db_name,
                    'External Reference': ext_ref
                })

    return reference_data, data_source_mapping


def extract_multiple_values(root, worksheet):
    """Extracts the actual measure values used in Multiple Values if present."""
    measures = []
    groupfilters = worksheet.findall(".//groupfilter[@function='member']")
    for groupfilter in groupfilters:
        member = groupfilter.get('member')
        if member:
            clean_member = member.replace('&quot;', '').strip()
            clean_member = clean_member.strip('"')  # Remove surrounding quotes
            measures.append(clean_member)
    return " + ".join(measures) if measures else ""

def extract_visuals_and_layouts(root):
    visual_data = []
    worksheets = root.findall('.//worksheet')
    for worksheet in worksheets:
        ws_name = worksheet.get('name')
            # 🔍 Detect if parameters are used in this worksheet
        is_parameter = False
        for dependency in worksheet.findall('.//datasource-dependencies'):
            if dependency.get("datasource") == "Parameters":
                is_parameter = True
                break

        rows = [row.text for row in worksheet.findall('.//rows') if row.text]
        columns = [col.text for col in worksheet.findall('.//cols') if col.text]
        filters = [filt.get('column') for filt in worksheet.findall('.//filter') if filt.get('column')]
        
        extracted_measures = extract_multiple_values(root, worksheet)
        
        # Replace Multiple Values in Rows while keeping other values
        if any('Multiple Values' in r for r in rows) and extracted_measures:
            rows = [r.replace('Multiple Values', extracted_measures) if 'Multiple Values' in r else r for r in rows]

    # Legend (Color) Parsing
        legend_field = None
        for pane in worksheet.findall('.//pane'):
            encodings = pane.find('.//encodings')
            if encodings is not None:
                for encoding in encodings:
                    if encoding.tag == 'color':
                        legend_field = encoding.get('column')
                        break  # Take the first color encoding found

        # Detect if this is a Map worksheet
        is_map = False
        if any('Latitude (generated)' in r for r in rows) and any('Longitude (generated)' in c for c in columns):
            is_map = True
        if worksheet.find(".//style-rule[@element='map']") is not None:
            is_map = True
        
        if is_map:
            rows.clear()
            columns.clear()
            panes = worksheet.findall('.//pane')
            for pane in panes:
                encodings = pane.find('.//encodings')
                if encodings is not None:
                    for encoding in encodings:
                        column = encoding.get('column')  # Extract the 'column' attribute
                        if column:
                            columns.append(column)

         # If rows and columns are empty, use encodings
        if not rows and not columns:
            panes = worksheet.findall('.//pane')
            for pane in panes:
                encodings = pane.find('.//encodings')
                if encodings is not None:
                    for encoding in encodings:
                        column = encoding.get('column')  # Extract the 'column' attribute
                        if column:
                            columns.append(column)
        
        # Keep Measure Names in Columns and Filters
        visual_data.append({
            'Type': 'Worksheet',
            'Source': ws_name,
            'Rows': ', '.join(rows),
            'Columns': ', '.join(columns),
            'Filters': ', '.join(filters),
            'Legend': legend_field or '',
            'is_parameter': is_parameter

        })


    
    dashboards = root.findall('.//dashboard')
    for dashboard in dashboards:
        db_name = dashboard.get('name')
        worksheets_in_dashboard = set()
        zones = dashboard.findall('.//zone')
        for zone in zones:
            view = zone.find('.//view')
            if view is not None:
                worksheet_name = view.get('name')
                if worksheet_name:
                    worksheets_in_dashboard.add(worksheet_name)
        worksheet_list = ', '.join(worksheets_in_dashboard)
        visual_data.append({
            'Type': 'Dashboard',
            'Source': db_name,
            'Worksheets': worksheet_list,
            'Rows': '',
            'Columns': '',
            'Filters': '',
            'Legend': ''

        })
    
    return visual_data


def parse_workbook(twb_file_path):
    """Parses the .twb file to extract calculations, visuals, and external file references."""
    tree = ET.parse(twb_file_path)
    root = tree.getroot()

    # Extract external file references and data source mapping
    references, data_source_mapping = extract_references_and_links(root)

    # Extract calculations and usage with data_source_mapping applied
    calculations_mapping, usage_mapping = extract_calculations_and_references(root, data_source_mapping)

    # Extract visuals and layout information
    visuals = extract_visuals_and_layouts(root)

    return calculations_mapping, usage_mapping, references, visuals

def find_csv_or_hyper_files(extract_dir):
    csv_files = []
    hyper_files = []

    # Walk through the extracted directory to find CSV or Hyper files
    for root, dirs, files in os.walk(extract_dir):
        for file in files:
            if file.endswith('.csv'):
                csv_files.append(os.path.join(root, file))
            elif file.endswith('.hyper'):
                hyper_files.append(os.path.join(root, file))

    return csv_files, hyper_files

def extract_tableau_workbook(file_path, main_output_dir, return_data=False):
    """Extract Tableau workbook data and save it to the main output folder."""
    # Dynamically Set Directories
    BASE_DIR = os.getcwd()  # Get the current working directory
    OUTPUT_DIR = os.path.join(BASE_DIR, "output")
    extract_dir = os.path.join(OUTPUT_DIR, "input_tableau_output")  # Ensures data is in output/input_tableau_output


    # ✅ Ensure `output/` and `input_tableau_output/` directories exist
    os.makedirs(extract_dir, exist_ok=True)

    # Extract the .twb file from .twbx
    if file_path.endswith('.twbx'):
        twb_file = extract_twbx(file_path, extract_dir)  # ✅ Extract into fixed "output/"
    else:
        twb_file = file_path

    if not twb_file:
        raise ValueError("No .twb file found in the .twbx package or invalid file path.")


    # Parse the .twb file
    calculations, usage, references, visuals = parse_workbook(twb_file)

    # Find CSV and Hyper files
    csv_files, hyper_files = find_csv_or_hyper_files(extract_dir)

    # Create a CSV preview
    csv_preview = []
    if csv_files:
        for csv_file in csv_files:
            df = pd.read_csv(csv_file, nrows=3)
            csv_preview.append({
                'file': csv_file,
                'preview': df.to_dict(orient='records')
            })

    # Consolidate all extracted data
    extracted_data = {
        'calculations': calculations,
        # 'usage': usage,
        # 'references': references,
        'visuals': visuals,
        'csv_files': csv_files,
        'hyper_files': hyper_files,
        'csv_preview': csv_preview
    }

    # ✅ Save extracted data inside the fixed "output/" folder
    save_to_output_folder(extracted_data, 'tableau_extracted_data.json', OUTPUT_DIR)

    print(f"✅ Extraction completed. All data saved inside: {OUTPUT_DIR}")



if __name__ == "__main__":
    # Ask the user for the .twbx/.twb file path
    file_path = input("Enter the path to the Tableau .twbx or .twb file: ").strip()

    # Validate the input file
    if not os.path.isfile(file_path):
        print("Error: The specified file does not exist.")
    elif not file_path.endswith(('.twbx', '.twb')):
        print("Error: The file must be a .twbx or .twb Tableau file.")
    else:
        # Use the main directory's output folder
        main_directory = os.path.dirname(os.path.dirname(file_path))

        try:
            # Extract Tableau workbook
            extract_tableau_workbook(file_path, main_directory)
        except Exception as e:
            print(f"An error occurred during extraction: {e}")