import json


def save_json(fields, output_path, ordered_texts=None, readable_lines=None, text_between_barcodes=None):
    result = {
        "type": "structured",
        "all_text": ordered_texts if ordered_texts is not None else [],
        "readable_lines": readable_lines if readable_lines is not None else [],
        "fields": fields,
    }

    if text_between_barcodes is not None:
        result["text_between_barcodes"] = text_between_barcodes

    with open(output_path, "w", encoding="utf-8") as file:
        json.dump(
            result,
            file,
            indent=4,
            ensure_ascii=False,
        )


def save_text(fields, output_path, ordered_texts=None, readable_lines=None):
    with open(output_path, "w", encoding="utf-8") as file:
        file.write("=== ALL EXTRACTED TEXT (READING ORDER) ===\n")
        if ordered_texts:
            for item in ordered_texts:
                file.write(f"{item}\n")
        else:
            file.write("(none)\n")

        file.write("\n=== READABLE LINES ===\n")
        if readable_lines:
            for line in readable_lines:
                file.write(f"{line}\n")
        else:
            file.write("(none)\n")

        file.write("\n=== KEY-VALUE FIELDS ===\n")
        if fields:
            for key, value in fields.items():
                file.write(f"{key}: {value}\n")
        else:
            file.write("(none)\n")