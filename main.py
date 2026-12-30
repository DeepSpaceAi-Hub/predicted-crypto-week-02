#!/usr/bin/env python3
import os, shutil, sys
def main():
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    if os.path.exists(src):
        shutil.copyfile(src, os.path.join(out_dir, "PREDICTED.json"))
        print("PREDICTED.json copied to", out_dir)
    return 0
if __name__ == "__main__":
    sys.exit(main())
