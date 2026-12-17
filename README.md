File	Responsibility
main.py	Application entry point; accepts input and starts processing
config.py	Central configuration for paths and OCR settings
ocr/engine.py	Initializes PaddleOCR and runs OCR
ocr/preprocessing.py	Image loading, grayscale, resizing, denoising, CLAHE
ocr/orientation.py	Tests rotations and selects the best orientation
ocr/extraction.py	Extracts dynamic key-value pairs from OCR results
processing/image_pipeline.py	Coordinates preprocessing, orientation, OCR and extraction
processing/result_formatter.py	Produces the required JSON and TXT output
utils/file_utils.py	Creates directories and handles file paths
tests/	Tests individual modules independently

The important distinction is that OCR recognition and information extraction are separate responsibilities.

For example:
- PaddleOCR recognizes text and its coordinates.
- The extraction module interprets those text blocks as key-value pairs.
- The formatter converts the extracted fields into your required JSON structure.
We should not mix these responsibilities.