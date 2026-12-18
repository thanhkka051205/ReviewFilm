"""Local YouTube kit. Draw type on selected frames, leave lower right clear."""
from pathlib import Path
from io import BytesIO
from tempfile import TemporaryDirectory
import re, unicodedata, math, zipfile
from PIL import Image, ImageStat, ImageDraw, ImageEnhance, ImageFilter
from config import check_cancelled, run_cancellable_subprocess, RenderCancelledError
from metadata_generator import _load_clean_font

def short(t,n):
    t=' '.join(str(t or '').replace('<','').replace('>','').split()).strip(' .,!–|')
    if len(t)<=n:return t
    return (t[:n-1].rsplit(' ',1)[0] or t[:n-1]).strip(' .,')+'…'

def titles(title,lines,genre,opt,episodes):
    film=short(title,59) or 'Tổng hợp phim'
    anime=genre in ('anime_recap','anime')
    donghua=genre in ('donghua_3d','hh3d')
    category='Anime' if anime else 'Hoạt hình 3D' if donghua else 'Phim'
    tag='#ReviewAnime #TomTatAnime' if anime else '#HH3D #Donghua' if donghua else '#ReviewPhim #TomTatPhim'
    season=short(opt.get('season'),12) if episodes>1 else ''
    if season.casefold() in film.casefold():season=''
    film=short(f'{film} {season}',70)
    key=re.sub(r'[^\w]','',unicodedata.normalize('NFKD',title).encode('ascii','ignore').decode())[:42]
    sample=next((short(re.split(r'[.!?。]',x)[0],70) for x in lines[:8] if len(x.split())>=5),film)
    prefix='ALL IN ONE' if episodes>1 else 'Review '+category
    a=short(opt.get('yt_title740'),98) or short(f'{prefix} | {sample} • {film}',98)
    b=short(f'{film} | {sample}',98)
    c=short(f'{prefix} | {film} • {episodes} tập' if episodes>1 else f'Tóm tắt {film} | {sample}',98)
    hook=short(opt.get('yt_hook740'),46) or short(re.sub(r'(?i)\b(?:ss|season|mùa)\s*\d+\b','',film),38) or film
    desc=short(opt.get('yt_description740'),920) or (short(' '.join(lines[:2]),390)+'\n\n'+
        (f'Cùng theo dõi {film} qua {episodes} tập, từ lựa chọn đầu tiên đến hệ quả về sau.' if episodes>1 else f'Cùng nhìn lại những bước ngoặt trong {film}.'))
    tags=opt.get('yt_tags740') or tag+(' #'+key if key else '')
    tags=' '.join(dict.fromkeys('#'+x for x in re.findall(r'\w+',str(tags))[:10]))
    return [a,b,c],hook,desc,tags

def frame(video,t,stop):
    result=run_cancellable_subprocess(['ffmpeg','-v','error','-nostdin','-ss',f'{t:.3f}','-i',str(video),
        '-map','0:v:0','-frames:v','1','-vf','scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720',
        '-threads','1','-f','image2pipe','-vcodec','mjpeg','-q:v','2','-'],cancel_event=stop,timeout=20)
    im=Image.open(BytesIO(result.stdout)).convert('RGB')
    small=im.resize((192,108))
    g=small.convert('L');st=ImageStat.Stat(g)
    contrast=st.stddev[0]
    sharpness=ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES).crop((3,3,189,105))).mean[0]
    saturation=ImageStat.Stat(small.convert('HSV')).mean[1]
    score=contrast+.85*sharpness+.14*saturation-.38*abs(st.mean[0]-122)
    return score,im

def fit(draw,text,maxw,limit):
    for size in range(limit,17,-2):
        font=_load_clean_font(size)
        if draw.textlength(text,font=font)<=maxw:return font
    return _load_clean_font(16)

def design(img,label,hook,palette,dest):
    im=ImageEnhance.Color(img).enhance(1.2)
    im=ImageEnhance.Contrast(im).enhance(1.07).convert('RGBA')
    shade=Image.new('RGBA',im.size)
    draw=ImageDraw.Draw(shade)
    for y in range(360,720):
        draw.line((0,y,1279,y),fill=(4,7,19,round(224*((y-360)/360)**1.36)))
    im=Image.alpha_composite(im,shade)
    draw=ImageDraw.Draw(im)
    accent=['#64FA90','#54EAFF','#FFE44C'][palette]
    words=hook.upper().split()
    lines=[' '.join(words)]
    if len(words)>1 and draw.textlength(lines[0],font=_load_clean_font(79))>1020:
        k=min(range(1,len(words)),key=lambda j:abs(len(' '.join(words[:j]))-len(' '.join(words[j:]))))
        lines=[' '.join(words[:k]),' '.join(words[k:])]
    y=668
    for n,txt in enumerate(reversed(lines)):
        font=fit(draw,txt,1002,94 if not n else 74)
        bbox=draw.textbbox((0,0),txt,font=font,stroke_width=5)
        xy=(47-bbox[0],y-bbox[3])
        draw.text((xy[0]+4,xy[1]+6),txt,font=font,fill='#070B16',stroke_width=6,stroke_fill='#070B16')
        draw.text(xy,txt,font=font,fill=accent if not n else 'white',stroke_width=5,stroke_fill='#090E1C')
        y-=bbox[3]-bbox[1]+7
    f=fit(draw,label,550,42);box=draw.textbbox((0,0),label,font=f)
    w=box[2]-box[0]
    draw.rounded_rectangle((47,y-70,90+w,y-8),radius=11,fill=accent)
    draw.text((68-box[0],y-39-(box[3]+box[1])/2),label,fill='#09131D',font=f)
    im.convert('RGB').save(dest,quality=93,subsampling=0,optimize=True)

def make(root,shots,title,lines,genre,opt,marks,stop,episodes):
    if not shots or not lines:raise ValueError('Cần kịch bản và hình đã chọn để dựng ảnh bìa.')
    headings,hook,desc,tags=titles(title,lines,genre,opt,episodes)
    labels=['ALL IN ONE' if episodes>1 else 'REVIEW PHIM',f'{episodes} TẬP' if episodes>1 else 'TÓM TẮT',short(title,19).upper()]
    if episodes>1 and opt.get('_consecutive740'):labels[1]=f'TẬP 1–{episodes}'
    body=['GỢI Ý TIÊU ĐỀ',*[f'{k}. {v}' for k,v in zip('ABC',headings)],'','MÔ TẢ',desc,'',*marks,'',tags,'','ẢNH BÌA']
    pick=str(opt.get('yt_frame740') or '').strip()
    if pick and not re.fullmatch(r'(?:\d{1,2}@)?\d+(?:[.,]\d+)?',pick):raise ValueError('Mốc ảnh dùng giây hoặc tập@giây, ví dụ 2@82.5.')
    custom=None
    if pick:
        ep,_,t=pick.rpartition('@');t=float(t.replace(',','.'))
        custom=next(((epno,path,t) for epno,path,a,b in shots if epno==int(ep or shots[0][0]) and a<=t<b),None)
        if not custom:body.append('Mốc yêu cầu nằm ngoài cảnh đã chọn. Dùng ảnh tự chọn.')
    with TemporaryDirectory(dir=root) as tmp:
        tmp=Path(tmp);files=[];selected=set()
        for i,k in enumerate('ABC'):
            check_cancelled(stop)
            candidates=[]
            if i==0 and custom:candidates.append(custom)
            else:
                for j in range(3):
                    pct=(i+(j+.5)/3)/3
                    epno,path,a,b=shots[min(len(shots)-1,int(pct*len(shots)))]
                    candidates.append((epno,path,a+(b-a)*(.26+.21*j)))
            best=None
            for epno,path,t in candidates:
                if (str(path),round(t,2)) in selected:continue
                try:quality,im=frame(path,t,stop)
                except RenderCancelledError:raise
                except Exception:continue
                if best is None or quality>best[0]:best=quality,im,epno,t,path
            if not best:
                body.append(f'{k}. Không đọc được khung hình riêng, chọn lại mốc.')
                continue
            _,im,epno,t,path=best;selected.add((str(path),round(t,2)))
            dest=tmp/f'Bia_{k}.jpg'
            design(im,labels[i],hook,i,dest)
            files.append(dest)
            body.append(f'{k}. {hook} · Tập {epno} · {t:.2f}s nguồn')
        doc=tmp/'YouTube.txt'
        doc.write_text('\n'.join(body),encoding='utf-8-sig');files.append(doc)
        pack=tmp/'YouTube.zip'
        with zipfile.ZipFile(pack,'w',compression=zipfile.ZIP_DEFLATED) as archive:
            for f in files:archive.write(f,f.name)
        files.append(pack);check_cancelled(stop)
        return [f.replace(root/f.name) for f in files]

def series_pack(root,configs,scripts,used,selected,title,s,marks,stop):
    shots=[(i+1,configs[i].input_video,c['source_in'],c['source_out']) for i,c in selected]
    lines=[seg.narration_text for i in used for seg in scripts[i].segments]
    return make(root,shots,title,lines,configs[0].content_type,dict(s,_consecutive740=used==list(range(len(used)))),marks,stop,len(used))

def episode_pack(cfg,script,shots,options,stop):
    ids={cid for seg in script.segments for cid in seg.clip_indices}
    parts=[(1,cfg.input_video,c['start'],c['end']) for c in shots if c['index'] in ids]
    files=make(cfg.output_dir,parts,cfg.movie_title,[seg.narration_text for seg in script.segments],cfg.content_type,options,[],stop,1)
    return files,f"Đã tạo gói YouTube · {sum(f.suffix=='.jpg' for f in files)} ảnh bìa."

def rebuild(host,p,settings):
    """Recreate only the publishing assets from a completed compilation."""
    import threading,json
    from script_generator import ReviewScript
    state=host.state(p)
    group=state.get('publish_group740')
    if not group or not re.fullmatch(r'[a-f0-9]{32}',group):raise ValueError('Chưa có bản tổng hợp đã hoàn tất ở dự án tập đầu.')
    root=p/'tong_hop730'/group
    plan=host.read(root/'ke_hoach730.json')
    shots=[];lines=[];used=[]
    for ep in plan['episodes']:
        if ep['selected']==0:continue
        num=ep['number'];used.append(num)
        q=host.folder(ep['project_id']);src=q/host.state(q)['original']
        saved=host.read(root/f'tap_{num:02d}'/'nguon740.json',{})
        if saved.get('source')!=[src.name,src.stat().st_size,src.stat().st_mtime_ns]:
            raise ValueError(f'Tập {num} đã đổi phim. Tạo lại bản tổng hợp để dùng ảnh mới.')
        sc=ReviewScript.from_dict(host.read(root/f'tap_{num:02d}'/'script730.json'))
        lines.extend(seg.narration_text for seg in sc.segments)
        shots.extend((num,src,c['source_in'],c['source_out']) for c in plan['selected'] if c['episode']==num)
    files=make(root,shots,settings.get('series_title') or plan['title'],lines,sc.content_type,
               dict(settings,_consecutive740=used==list(range(1,len(used)+1))),plan.get('chapters740',[]),threading.Event(),len(used))
    links=host.saved(p,files)
    updated=[x for x in state.get('compilation_files',[]) if x['name'] not in ('Bia_A.jpg','Bia_B.jpg','Bia_C.jpg','YouTube.txt','YouTube.zip')]
    host.update(p,compilation_files=links+updated)
    return {'files':links,'project':host.project(p)}
