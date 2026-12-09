import logfire

def parse_text(file_path: str):
    """
    Parses plain text files.
    """
    with logfire.span("📄 Text Parsing", filename=file_path):
        try:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text = f.read()

            if not text.strip():
                logfire.warning(f"⚠️ Text file is empty: {file_path}")
            else:
                logfire.info(f"✅ Successfully parsed {len(text)} characters")

            return text
        except Exception as e:
            logfire.exception(f"❌ Text Parse Failed: {e}")
            raise e