from pathlib import Path
import os
import time

def patch(data):
    old = b'or enabled() or quality == "accurate":'
    new = b'or (enabled() and os.getenv("REVIEW_RX_ASR_ONLY") != "1") or quality == "accurate":'
    start = data.index(b'def _vulkan_source_cues(')
    end = data.index(b'\ndef ', start+1)
    block = data[start:end]
    if new in block:
        return data
    if block.count(old)!=1:
        raise ValueError("Sai phien ban script_generator.py")
    block=block.replace(old,new)
    nl = b'\r\n' if b'\r\n' in block else b'\n'
    for marker, line in [
        (b'                res = run_cancellable_subprocess(cmd,', '                print(f"[1A] Thu Vulkan {left/rate:.0f}-{right/rate:.0f}s", flush=True)'),
        (b'                match = re.search(', '                print("[1A] GPU:", next((x for x in log.splitlines() if expected.casefold() in x.casefold()), ""), flush=True)'),
        (b'                quota.warn(f"Vulkan ASR QC:', '                print(f"[1A] Chuyen sang Faster Whisper: {exc}", flush=True)'),
        (b'    return rows, detected', '    print(f"[1A] Vulkan OK: {len(rows)} cues, {detected}", flush=True)')]:
        if block.count(marker)!=1:
            raise ValueError("Khong khop ma nguon")
        block=block.replace(marker,line.encode()+nl+marker)
    return data[:start]+block+data[end:]

if __name__=='__main__':
    p=Path('script_generator.py')
    orig=p.read_bytes()
    result=patch(orig)
    compile(result,str(p),'exec')
    if orig!=result:
        backup=p.with_suffix('.py.pre_rx_'+str(time.time_ns()))
        backup.write_bytes(orig)
        print('Backup:',backup)
        tmp=p.with_suffix('.tmp_'+str(time.time_ns()))
        tmp.write_bytes(result)
        os.replace(tmp,p)
    print('RX ASR patch OK')
