"""D25 static mode-transition evidence, no hardware access.
Verify exact instructions of reviewed V2.0.5; no complete CFG or pinout claim.
"""
import argparse
from pathlib import Path
from d23_bw600_firmware_audit import extract, dispatch, BASE

ANCHORS = (
    (0x1e017ae, "c6ff00501e0065fc0001", "dispatcher r6=PORTA, r5=PORTB"),
    (0x1e02086, "016f10f29c1000f90fe010e09a009c3020709818", "CC branch"),
    (0x1e020ae, "016f10f2881000f90fe010e09600983020709418", "CR branch"),
    (0x1e020c2, "016f10f27e1000f90fe010e09400963020709218", "CP branch"),
    (0x1e02106, "016f10f25c1000f90fe010e07a007c3020707818", "CDC branch"),
    (0x1e0211a, "016f10f2521000f90fe010e078007a3020707618", "CDCDC branch"),
    (0x1e0212e, "016f10f24810b07010f90ce0917011f90ae0", "CDxn mode/state assignment"),
    (0x1e0214e, "004cf0b1084c004a70b0084a", "common PA3/PB0 OUT clear"),
    (0x1e0215c, "016f10f23110c07010f90ce0786eee1f", "0x51 changes internal state and rejoins common path"),
    (0x1e02178, "107010f90ce0004cf0b1084c004a70b0084a", "alternate state path clears both OUT bits"),
)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    args=p.parse_args()
    code=extract(args.archive)
    m=dispatch(code)
    for cmd,addr in ((0x47,0x1e02086),(0x49,0x1e020ae),(0x4a,0x1e020c2),(0x4e,0x1e02106),(0x4f,0x1e0211a),(0x50,0x1e0212e),(0x51,0x1e0215c)):
        assert m[cmd]==addr
    for addr,encoded,meaning in ANCHORS:
        b=bytes.fromhex(encoded)
        assert code[addr-BASE:addr-BASE+len(b)]==b,hex(addr)
        print(f"{addr:08X} {meaning}")
    print("D25_PASS",len(ANCHORS),"static anchors, 7 dispatcher bindings; not physical proof")
if __name__=="__main__": main()
