"""Write the pack contract as JSON Schema: python -m app.tools.export_schema > schema.json"""
import json

from app.engine import schemas

if __name__ == "__main__":
    print(json.dumps(schemas.json_schemas(), indent=2))
