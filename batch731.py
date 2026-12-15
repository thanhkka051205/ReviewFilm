"""Bounded episode scheduling and atomic subtitle artifacts (7.31)."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import os
import re
import shutil
import zipfile


def workers(settings, count):
    # Do not multiply per-render FFmpeg pools by twenty on a desktop.
    try:
        requested = int(settings.get('worker_count', 2))
    except (TypeError, ValueError, OverflowError):
        requested = 2
    return max(1, min(count, 3, max(1, requested)))


def ordered_map(fn, items, settings):
    items = list(items)
    if not items:
        return []
    if workers(settings, len(items)) == 1:
        return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=workers(settings, len(items))) as pool:
        return list(pool.map(fn, items))


def atomic_copy(src, dst):
    src, dst = Path(src), Path(dst)
    if src.resolve() == dst.resolve():
        return
    tmp = dst.with_name(uuid4().hex + '.part')
    try:
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def plain_text(cues, dest):
    dest = Path(dest)
    tmp = dest.with_name(uuid4().hex + '.part')
    try:
        tmp.write_text('\n'.join(str(c['text']).strip() for c in cues if str(c['text']).strip())+'\n', encoding='utf-8-sig')
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)
    return dest


def valid_cues(path, duration):
    from script_generator import parse_srt_file
    cues = parse_srt_file(path)
    if not cues:
        raise ValueError('Tệp cần có mốc SRT hợp lệ; TXT văn bản thường không có mốc thời gian.')
    if duration and (max(c['end'] for c in cues) > duration + max(2, duration*.025) or min(c['start'] for c in cues)>=duration):
        raise ValueError('Mốc phụ đề vượt thời lượng phim. Kiểm tra đúng tập.')
    return cues


def subtitle_bundle(ui, job):
    """Gather successful outputs only; explicit per-episode labels avoid basename collisions."""
    from config import check_cancelled
    first = ui.folder(job['ids'][0])
    dest = first/'phu_de_hang_loat'/job['group']; dest.mkdir(parents=True,exist_ok=True)
    target=dest/'Phu_de_va_loi_thoai.zip'; tmp=dest/'bundle.part'
    report=[]; count=0
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for i,(pid,row) in enumerate(zip(job['ids'],job['rows']),1):
                check_cancelled(job['stop'])
                if not row.get('ok'):
                    report.append(f"{i:02d} {row['name']}: {row.get('message','Chua xong')}")
                    continue
                p=ui.folder(pid); data=row.get('data') or {}
                name=re.sub(r'[^\w .-]+','_',row['name'])[:85].strip('. ') or 'Tap'
                for k in ('srt','text'):
                    src=p/str(data.get(k) or '')
                    if src.is_file() and src.parent==p:
                        z.write(src,f'{i:02d}_{name}{src.suffix}')
                report.append(f"{i:02d} {row['name']}: {data.get('hint','OK')}")
                count+=1
            z.writestr('Bao_cao.txt','\n'.join(report))
        if count:
            tmp.replace(target)
            files=ui.saved(first,[target]);job['combined']=files
            old=ui.state(first).get('combined') or []
            ui.update(first,combined=[*old,*files])
            job['message']=f'Đã lấy SRT/TXT {count}/{len(job["ids"])} tập. ZIP gồm các tập thành công và báo cáo.'
    finally:
        tmp.unlink(missing_ok=True)
