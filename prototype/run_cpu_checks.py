"""One CPU-only entrypoint. Add --native for BLAKE3/Rust compile parity."""
import argparse
from pathlib import Path
import subprocess
import sys
import unittest


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--native',action='store_true')
    args=parser.parse_args();here=Path(__file__).resolve().parent
    gate=subprocess.run([sys.executable,'-B',str(here/'run_checks.py')],cwd=here)
    if gate.returncode: return gate.returncode
    names=['test_security','test_sorted_experts','test_normalization','test_catalog_padding',
           'test_theory_derivations','test_construction_comparison','test_sampling_boundaries',
           'test_private_reads','test_sampling_accounting','test_t9_layer']
    if args.native: names.append('test_native_bridge')
    suite=unittest.defaultTestLoader.loadTestsFromNames(names)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): return 1
    if args.native:
        from native_bridge import run_parity
        out=here/'results'/'native_compile_parity.json';out.parent.mkdir(exist_ok=True)
        run_parity(out)
    return 0


if __name__=='__main__': sys.exit(main())
