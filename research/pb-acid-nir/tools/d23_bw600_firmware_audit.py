"""Read-only offline inspection of published BW600 V2.0.5.
No device, flash or command transport. Derived from documented JLFS layout.
Run with archive path and a local output directory (not published firmware).
"""
import argparse, binascii, hashlib, struct, zipfile
from pathlib import Path

ARCHIVE_SHA="3a524ea66e924065126c0b5ce44494ad95fd0cc40bf6feeb1532fea095fbc294"
APP_SHA="362bd10a3c988627474397f7011f4f8b8069226e34a442e1bdac26c800fc9e5c"
BASE=0x1e00120
TABLE=0x1e017ee
EXIT=0x1e021c4

def sha(b): return hashlib.sha256(b).hexdigest()

def unscramble(b,key):
    a=bytearray(b)
    for i in range(len(a)):
        a[i]^=key&255
        key=((key<<1)^(0x1021 if key&0x8000 else 0))&65535
    return bytes(a)

def entry(b):
    if len(b)!=32 or binascii.crc_hqx(b[2:],0)!=int.from_bytes(b[:2],"little"):
        raise ValueError("JLFS header CRC mismatch")
    return struct.unpack("<HHIIBBH16s",b)

def extract(p):
    if sha(p.read_bytes())!=ARCHIVE_SHA: raise ValueError("not reviewed archive")
    with zipfile.ZipFile(p) as z:
        n=[i for i in z.infolist() if i.filename.endswith(".bin")]
        if len(n)!=1 or n[0].file_size!=712704: raise ValueError("wrong member")
        b=z.read(n[0])
    if b[16:22]!=b"AC632N": raise ValueError("chip")
    for off in range(32,512,32):
        e=entry(unscramble(b[off:off+32],65535))
        if e[-1].rstrip(b"\0\xff")==b"app_dir_head" and e[4]==0x81:
            base=e[2]; break
    else: raise ValueError("no app_dir_head")
    assert base==0x4000
    a=b"".join(unscramble(b[base+i:base+i+32],(0x8d07^(i>>2))&65535) for i in range(0,len(b)-base,32))
    h=entry(a[:32])
    assert h[2]==BASE and h[-1].rstrip(b"\0\xff")==b"app_area_head"
    e=entry(a[32:64]); assert e[-1].rstrip(b"\0\xff")==b"app.bin" and e[2]==0x120
    code=a[e[2]:e[2]+e[3]]
    assert len(code)==688088 and binascii.crc_hqx(code,0)==e[1]==0xf215 and sha(code)==APP_SHA
    return code

def elf(code):
    # Synthetic analysis wrapper, not a vendor ELF or flashable image.
    # Machine 0xf2 established by official clang -target q32s probe.
    names=b"\0.text\0.shstrtab\0"; off=52; noff=off+len(code); soff=(noff+len(names)+3)&~3
    h=struct.pack("<16sHHIIIIIHHHHHH",b"\x7fELF\x01\x01\x01"+bytes(9),2,0xf2,1,BASE,0,soff,0,52,0,0,40,3,2)
    s=lambda *x:struct.pack("<10I",*x)
    return h+code+names+bytes(soff-noff-len(names))+bytes(40)+s(1,1,6,BASE,off,len(code),0,0,2,0)+s(7,3,0,0,noff,len(names),0,0,1,0)

def dispatch(code):
    assert code[0x1e017ec-BASE:TABLE-BASE]==bytes.fromhex("b200")
    return {cmd:TABLE+2*struct.unpack_from("<H",code,TABLE-BASE+2*(cmd-3))[0] for cmd in range(3,0x52)}

def main():
    p=argparse.ArgumentParser(); p.add_argument("archive",type=Path); p.add_argument("out",type=Path); args=p.parse_args()
    code=extract(args.archive); m=dispatch(code)
    assert m[3]==0x1e0188c and m[5]==0x1e018e6 and m[0x25]==0x1e01cae
    assert [m[x] for x in (0x4e,0x4f,0x50)]==[0x1e02106,0x1e0211a,0x1e0212e]
    unused=[4,6,*range(8,0x20),0x30,0x36,*range(0x38,0x45)]
    assert [k for k,v in m.items() if v==EXIT]==unused
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"app.analysis.elf").write_bytes(elf(code))
    (args.out/"dispatch.tsv").write_text("command\ttarget\n"+"".join(f"{k:02X}\t{v:08X}\n" for k,v in m.items()),encoding="ascii")
    print("D23_PASS",len(code),"app bytes;",len(m),"entries;",len(unused),"default exits; CRC and source hash matched")
if __name__=="__main__": main()
