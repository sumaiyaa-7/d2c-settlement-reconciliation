"""Run the whole pipeline end to end:  python run_all.py"""
import subprocess
import sys

STEPS = ["src/generate_data.py", "src/reconcile.py", "src/build_excel.py", "src/build_powerbi.py"]

for step in STEPS:
    print(f"\n=== {step} ===")
    subprocess.run([sys.executable, step], check=True)
print("\nDone. Open excel/D2C_Settlement_Recon_Nov2026.xlsx and see powerbi/BUILD_GUIDE.md")
