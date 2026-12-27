#!/usr/bin/env python3
import os
import shutil
import json
import sys

def main():
    # Resolve PREDICTED.json path
    current_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(current_dir, "PREDICTED.json"),
        "/bot/PREDICTED.json"
    ]
    
    source_path = None
    for c in candidates:
        if os.path.exists(c):
            source_path = c
            break
            
    if not source_path:
        print("Error: PREDICTED.json not found.", file=sys.stderr)
        sys.exit(1)
        
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(output_dir, exist_ok=True)
    
    dest_path = os.path.join(output_dir, "PREDICTED.json")
    
    shutil.copyfile(source_path, dest_path)
    
    # Verify byte-identical copy
    with open(source_path, "rb") as f1, open(dest_path, "rb") as f2:
        if f1.read() != f2.read():
            print("Error: Copy verification failed.", file=sys.stderr)
            sys.exit(1)
            
    summary = {
        "status": "success",
        "source": source_path,
        "destination": dest_path
    }
    print(json.dumps(summary))

if __name__ == "__main__":
    main()
