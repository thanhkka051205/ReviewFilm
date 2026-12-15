/* Pure matching helper: suggestions only. Batch mapping is confirmed by the user. */
(function(root){
  const norm = name => String(name||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/đ/gi,'d').toLowerCase()
    .replace(/\.(srt|txt|mp4|mkv|mov|avi|webm|m4v)$/,'').replace(/[._-]+/g,' ').replace(/\s+/g,' ').trim();
  const stem = name => norm(name).replace(/\s+(?:vi|vie|vietnamese|en|eng|english|ja|jpn|zh|chi|subtitles?|sub|goc chuan)$/,'').trim();
  function episode(name){
    const n=norm(name), a=n.match(/\bs\s*(\d+)\s*e\s*(\d+)\b/), b=n.match(/\b(?:season|ss|mua)\s*(\d+)\s*(?:tap|episode|ep|e)\s*(\d+)\b/);
    if(a||b){const m=a||b;return {season:+m[1],ep:+m[2]};}
    const c=n.match(/\b(?:tap|episode|ep)\s*(\d+)\b/);return c?{season:null,ep:+c[1]}:null;
  }
  function suggest(file,projects,current){
    const exact=projects.filter(p=>stem(p.name)===stem(file));
    if(exact.length===1)return exact[0].id;
    const e=episode(file);
    if(e){const hits=projects.filter(p=>{const x=episode(p.name);return x&&x.ep===e.ep&&(e.season===null||x.season===e.season);});if(hits.length===1)return hits[0].id;return '';}
    return projects.length===1?projects[0].id:current||'';
  }
  const api={norm,episode,suggest};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.Batch731=api;
})(typeof globalThis==='undefined'?this:globalThis);
