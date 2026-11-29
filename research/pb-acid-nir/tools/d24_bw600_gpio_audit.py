"""D24 static evidence anchors for the reviewed BW600 V2.0.5 binary.
No GPIO access, no patched firmware, no physical pin/level assertion.
Reuses D23 exact archive extraction.
"""
from pathlib import Path
import argparse
from d23_bw600_firmware_audit import BASE, extract

# SDK AC632N.h blob f19fab0ff2c3c565172eea1c9afb5d9f5586cd8a:
# ls_base=0x1e0000; map_adr=(64*group+address)*4; OUT at offset zero.
PORT_A=0x1e0000+64*0x50*4
PORT_B=0x1e0000+64*0x51*4
assert (PORT_A,PORT_B)==(0x1e5000,0x1e5100)

# Exact instruction bytes checked against source image; interpretation
# independently inspected with official q32s objdump, not inferred from bytes alone.
ANCHORS=(
    (0x1e01184,"c2ff00501e000344f3b10b4403709b62","stop: PA3 OUT clear, RAM flag +9 zero"),
    (0x1e01194,"22fc000100f401298b62","stop: PB0 OUT set, RUN zero"),
    (0x1e27582,"c0ff00511e0000f40109","mode-7 branch: PB0 OUT set"),
    (0x1e275c2,"c0ff00501e0000f4080900f905e0996a","CDC region: PA3 OUT set and flag +9 write"),
    (0x1e27640,"c0ff00501e0000f408096068996a","CDC region: PA3 OUT set and flag +9 write"),
    (0x1e27726,"c0ff00501e0001080042f0b108429a6e","CDC region: PA3 OUT clear and flag +9 write"),
    (0x1e27764,"c0ff00511e000108004270b00842","CDC region: PB0 OUT clear"),
    (0x1e01b7c,"00f908e001f908f002f909f0","live reads RUN and two raw status bytes"),
)

def main():
    p=argparse.ArgumentParser(); p.add_argument("archive",type=Path); args=p.parse_args()
    code=extract(args.archive)
    for addr,encoded,meaning in ANCHORS:
        expected=bytes.fromhex(encoded)
        assert code[addr-BASE:addr-BASE+len(expected)]==expected,hex(addr)
        print(f"{addr:08X} {meaning}")
    print("D24_PASS",len(ANCHORS),"static byte anchors, exact archive, SDK register arithmetic")
if __name__=="__main__": main()
