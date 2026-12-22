"""Deterministic shortlist for longer series. AI still writes against original local refs."""
import re, math, csv
from collections import Counter
from source_context import references
from config import check_cancelled

RULES=[
    ('Mục tiêu / quyết định',r'quyết định|buộc phải|tìm kiếm|hứa|nhiệm vụ|kế hoạch|đồng ý|từ chối|lựa chọn|cứu|bảo vệ|守る|約束|決め|任務|助け|決心|决定|保护|计划|必须|选择|拯救|promise|decid|mission|rescue|refus'),
    ('Động cơ / quan hệ',r'vì muốn|bởi vì|lý do|nguyên nhân|để cứu|giấu chuyện|hóa ra là|nhận ra rằng|thực ra|tha thứ|cắt đứt|đổi phe|trở mặt|tái hợp|liên minh|đánh đổi|bất chấp|裏切り|理由|本当は|原因|为了|為了|原谅|because|in order to|forgive'),
    ('Bước ngoặt / manh mối',r'sự thật|hóa ra|thì ra|phát hiện|bí mật|bất ngờ|lộ diện|manh mối|tỉnh ngộ|đánh thức|thức tỉnh|tiết lộ|thú nhận|phản bội|thân phận|真相|秘密|実は|正体|裏切|覚醒|気づ|发现|原来|背叛|觉醒|身份|secret|discover|betray|truth|reveal'),
    ('Xung đột / hệ quả',r'vì thế|khiến|đổi lại|thất bại|chiến thắng|biến mất|bị bắt|trốn thoát|tấn công|hy sinh|hi sinh|đánh bại|ngăn chặn|chia tay|đột phá|đối mặt|thừa nhận|tỏ tình|trở thành|quay lại|逃げ|勝つ|倒す|戦い|救出|負け|死亡|失败|突破|危険|危机|攻击|破坏|获胜|defeat|consequence|escape|attack|sacrifice|confess')
]
RULES=[(k,re.compile(v,re.I)) for k,v in RULES]
FILLER=re.compile(r'^(?:ừ|ờ|à|vâng|cảm ơn|xin chào|thế à|được rồi|dạ|thật sao|うん|うーん|はい|そうか|ありがとう|えっ|嗯|好|哦|谢谢|yes|no|ok|thanks|hello)[。… !.?,！？]*$',re.I)

def features(c,focus):
    refs=references(c)
    dialogue=[v for k,v in refs.items() if k.startswith('D')]
    text=' '.join(refs.values()).casefold()
    key=re.sub(r'\W+','',' '.join(dialogue).casefold())
    hits=[label for label,rx in RULES if rx.search(text)]
    score=1+2.8*len(hits)
    if focus and any(term in text for term in focus):
        hits.append('Tuyến ưu tiên');score+=3.7
    shots=len(c.get('shot_ranges',[]))
    if shots>=3:score+=min(1.7,shots*.29);hits.append('Chuyển góc nhanh')
    if dialogue and sum(bool(FILLER.fullmatch(line.strip())) for line in dialogue)>=.6*len(dialogue):
        hits.append('Đối đáp ngắn');score-=3.2
    if (len(dialogue)>=5 or len(text.split())>54) and shots<=2 and not hits:
        hits.append('Thoại dày, ít đổi cảnh');score-=1.7
    if c['duration_sec']<2:score-=2.5
    return score,hits,key

def route(catalogues,opts,target,stop=None):
    from season_review730 import event_key
    speed=min(1.3,max(.65,float(opts.get('speed') or 1)))
    focus=[k.strip().casefold() for k in re.split('[,;|\n]',str(opts.get('focus',''))) if k.strip()]
    series=[];seen=set();totals=[]
    for ep,cat in enumerate(catalogues,1):
        check_cancelled(stop)
        rows=[]
        for c in cat['events']:
            score,why,key=features(c,focus)
            if opts.get("engine743") in ("acs","mix"):
                from writers743 import score as clip_score
                points=clip_score(c,score)
                score+=(points-50)*.024
                why.append(f"ACS {points}/100 · nhịp và diễn biến")
            dup=len(key)>=30 and key in seen
            if dup:why.append('Lặp nguyên thoại')
            if len(key)>=30:seen.add(key)
            seconds=min(c['duration_sec'],c.get('aim_words',c['duration_sec']*2.65*speed)/(3.55*speed)+float(opts.get('pause',120))/1000)
            rows.append(dict(id=event_key(ep,c['clip_index']),order=[ep,c['source_in']],start=c['source_in'],end=c['source_out'],
                cost=round(seconds,3),score=score,why=why,duplicate=dup,keep=False))
        if not rows:raise ValueError(f'Tập {ep} thiếu bằng chứng. Kiểm tra SRT và bộ lọc.')
        for i,r in enumerate(rows):
            if r['score']>=3.7 and not r['duplicate']:
                for a in (i-1,i+1):
                    if 0<=a<len(rows) and rows[a]['score']<3.7 and not rows[a]['duplicate'] and abs(r['start']-rows[a]['start'])<=16:
                        rows[a]['link']=1.35
        total=sum(r['cost'] for r in rows if not r['duplicate'])
        totals.append(total);series.append(rows)
    capacity=sum(totals)
    if not capacity:raise ValueError('Không có đủ cảnh để chọn.')
    wanted=min(float(target or .55*capacity),capacity)
    for ep,rows in enumerate(series,1):
        good=[r for r in rows if not r['duplicate']]
        if not good:continue
        targets=opts.get("_episode_targets")
        budget=min(totals[ep-1],float(targets[ep-1])) if targets else wanted*totals[ep-1]/capacity
        buckets=max(1,min(8,round(budget/max(1,totals[ep-1]/len(good))/3)))
        for i,r in enumerate(good):
            r['part']=min(buckets-1,int(i*buckets/len(good)))
            if i in (0,len(good)-1) and r['score']>=1:
                r['score']+=2.4;r['why'].append('Mở nút' if i==0 else 'Kết nối tập')
            if r.get('link'):
                r['score']+=r['link'];r['why'].append('Nối tình huống liền kề')
        # Give each phase a representative, then fill the remaining time by score
        # while favoring phases with few accepted events.
        current=0.;counts=Counter()
        while good and current<budget:
            pick=max(good,key=lambda r:(counts[r['part']]==0,r['score']-counts[r['part']]*.9,-r['start']))
            good.remove(pick)
            if current and current+pick['cost']>budget and current>=budget*.96:break
            if pick['score']<0 and current>budget*.87:break
            pick['keep']=True;counts[pick['part']]+=1;current+=pick['cost']
    rows=[r for group in series for r in group]
    selected=[r['id'] for r in rows if r['keep']]
    return dict(selected=selected,arc='Kể xuyên tập theo thời gian. Ưu tiên quyết định, biến cố, kết quả và nguyên nhân trực tiếp. '
        'Chỉ thuật lại những gì có căn cứ trong từng vùng. '+('Tập trung vào '+str(opts['focus'])[:150] if focus else ''),
        projected=round(sum(r['cost'] for r in rows if r['keep']),2),capacity=round(capacity,2),rows=rows)

def report(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.writer(f)
        out.writerow(['Tập','Mã cảnh','Từ giây','Đến giây','Quyết định','Căn cứ ưu tiên','Điểm','Giây kể dự kiến'])
        for r in rows:
            out.writerow([r['order'][0],r['id'],r['start'],r['end'],'Giữ' if r['keep'] else 'Lược',
                ', '.join(r['why']) or ('Phân bố theo mạch' if r['keep'] else 'Giới hạn thời lượng'),round(r['score'],2),r['cost']])

def chapters(used,durations):
    result=[];clock=0
    for i,d in zip(used,durations):
        t=round(clock)
        result.append(f'{t//3600:02d}:{t//60%60:02d}:{t%60:02d}  Tập {i+1}')
        clock+=d
    return result
