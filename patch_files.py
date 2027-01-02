import io, re
p = '/workspace/tashyibat-v2/app.html'
s = io.open(p, encoding='utf-8').read()

def rep(old, new, n=1):
    global s
    assert s.count(old) == n, (s.count(old), old[:90])
    s = s.replace(old, new, n)

# ---------- 1. cloud chunk transport ----------
rep("""  V.info=function(){""",
"""  V.putFileChunk=function(fid,n,b64){
    return api('PATCH','files/'+fid+'/c/'+n,{fields:{d:{stringValue:b64}}});
  };
  V.getFileChunk=function(fid,n){
    return api('GET','files/'+fid+'/c/'+n+'?mask.fieldPaths=d').then(function(j){
      return (j&&j.fields&&j.fields.d&&j.fields.d.stringValue)||'';
    }).catch(function(e){if(e&&e.status===404)return '';throw e});
  };
  V.delFileChunk=function(fid,n){
    return api('DELETE','files/'+fid+'/c/'+n).catch(function(){});
  };
  V.info=function(){""")

# ---------- 2. state defaults ----------
rep("rlog:[],itemDel:[]}", "rlog:[],itemDel:[],files:[],filesDel:[]}")

# ---------- 3. tab ----------
rep("""var TABS=[['items','البنود'],['pricing','التسعير'],['tasks','المراحل'],['daily','تقرير المكتب'],['log','سجل التقارير'],['mats','أسعار الخامات'],""",
"""var TABS=[['items','البنود'],['files','الملفات'],['pricing','التسعير'],['tasks','المراحل'],['daily','تقرير المكتب'],['log','سجل التقارير'],['mats','أسعار الخامات'],""")
rep("""  if(tab==='pricing')h+=tabPricing(p);""",
"""  if(tab==='files')h+=tabFiles(p);
  else if(tab==='pricing')h+=tabPricing(p);""")

# ---------- 4. feature code before tabTasks ----------
code = r"""
/* ===== ملفات المشروع: البيانات في الخزنة، البايتات أجزاء 700 كيلو على Firestore ===== */
var FMAX=15*1024*1024, FCHUNK=700*1024, FWARN=5*1024*1024;
var FDB=null;
function fdbOpen(){
  return new Promise(function(res,rej){
    if(FDB)return res(FDB);
    try{
      var r=indexedDB.open('tashyibat-files',1);
      r.onupgradeneeded=function(e){var db=e.target.result;if(!db.objectStoreNames.contains('f'))db.createObjectStore('f',{keyPath:'id'})};
      r.onsuccess=function(e){FDB=e.target.result;res(FDB)};
      r.onerror=function(){rej(r.error)};
    }catch(e){rej(e)}
  });
}
function fLocalGet(id){return fdbOpen().then(function(db){return new Promise(function(res){try{var q=db.transaction('f','readonly').objectStore('f').get(id);q.onsuccess=function(){res(q.result?q.result.b:null)};q.onerror=function(){res(null)}}catch(e){res(null)}})}).catch(function(){return null})}
function fLocalPut(id,b){return fdbOpen().then(function(db){return new Promise(function(res){try{var tr=db.transaction('f','readwrite');tr.objectStore('f').put({id:id,b:b,at:Date.now()});tr.oncomplete=function(){res(true)};tr.onerror=function(){res(false)}}catch(e){res(false)}})}).catch(function(){return false})}
function fSize(n){n=num(n);if(n>=1048576)return (Math.round(n/104857.6)/10)+' ميجا';return Math.max(1,Math.round(n/1024))+' كيلو'}
function fFilesOf(pid){return (S.files||[]).filter(function(f){return f&&f.projectId===pid})}
function fExt(n){var m=String(n||'').split('.');return m.length>1?m.pop().toLowerCase():''}
function fIsPdf(f){return /pdf/i.test(f.type||'')||fExt(f.name)==='pdf'}
function fHash(buf){
  if(!(window.crypto&&crypto.subtle))return Promise.resolve('h'+buf.byteLength+'_'+Date.now().toString(36));
  return crypto.subtle.digest('SHA-256',buf).then(function(d){
    var b=new Uint8Array(d),s='';for(var i=0;i<b.length;i++)s+=('0'+b[i].toString(16)).slice(-2);return s;
  });
}
function fB64(buf){var u=new Uint8Array(buf),s='';for(var i=0;i<u.length;i+=8192)s+=String.fromCharCode.apply(null,u.subarray(i,i+8192));return btoa(s)}
function fFromB64(str){var bin=atob(str),u=new Uint8Array(bin.length);for(var i=0;i<bin.length;i++)u[i]=bin.charCodeAt(i);return u}
function fUpload(f,blob,onProg){
  var n=Math.ceil(blob.size/FCHUNK),i=0;
  f.chunks=n;
  return new Promise(function(res,rej){
    (function step(){
      if(i>=n)return res(n);
      var part=blob.slice(i*FCHUNK,(i+1)*FCHUNK);
      part.arrayBuffer().then(function(buf){
        return CLOUDV.putFileChunk(f.id,i+1,fB64(buf));
      }).then(function(){i++;if(onProg)onProg(i,n);step()}).catch(rej);
    })();
  });
}
function fDownload(f,onProg){
  var n=num(f.chunks)||Math.ceil(num(f.size)/FCHUNK),i=1,parts=[];
  return new Promise(function(res,rej){
    (function step(){
      if(i>n){
        var blob=new Blob(parts,{type:f.type||'application/octet-stream'});
        fLocalPut(f.id,blob);
        return res(blob);
      }
      CLOUDV.getFileChunk(f.id,i).then(function(b64){
        if(!b64)throw new Error('empty');
        parts.push(fFromB64(b64));i++;if(onProg)onProg(i-1,n);step();
      }).catch(rej);
    })();
  });
}
function fSaveBlob(blob,name){
  var url=URL.createObjectURL(blob);
  var a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();
  setTimeout(function(){try{a.remove()}catch(e){}},1500);
  setTimeout(function(){try{URL.revokeObjectURL(url)}catch(e){}},180000);
  return url;
}
function fStateText(f,el){
  if(!el)return;
  fLocalGet(f.id).then(function(b){
    var cur=document.getElementById('fst-'+f.id);if(!cur)return;
    cur.innerHTML=b?'<b style="color:#0f766e">محفوظ على الجهاز</b>':'<b style="color:#b45309">محتاج نت عشان يتنزّل</b>';
  });
}
function tabFiles(p){
  var fs=fFilesOf(p.id);
  var del=(S.filesDel||[]).filter(function(d){return d.f&&d.f.projectId===p.id});
  var h=head('ملفات المشروع','إضافة ملف','file-add');
  h+='<input type="file" id="file-input" multiple accept=".pdf,.dwg,.dxf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx" style="display:none">';
  h+='<div class="tiny muted" style="margin:-2px 2px 10px;line-height:1.9">PDF بيفتح جوه التطبيق. DWG وغيره بينزل على الجهاز ويتفتح في برنامج التصميم. الحد ١٥ ميجا للملف.</div>';
  if(!fs.length)h+='<div class="card">'+emptyBox('لا توجد ملفات','ارفع لوحات PDF أو DWG للمشروع')+'</div>';
  else h+='<div class="card tight">'+fs.map(function(f){
    var nm=esc(f.name||'ملف'),sz=fSize(f.size),dt=f.at?esc(fmtDate(new Date(f.at).toISOString().slice(0,10))):'';
    var ext=(fExt(f.name)||'ملف').toUpperCase();
    return '<div class="row" style="align-items:flex-start"><div class="row-main">'+
      '<div class="row-title" style="font-size:13.5px">'+nm+'</div>'+
      '<div class="row-sub tiny">'+ext+' · '+sz+(dt?' · '+dt:'')+'</div>'+
      '<div class="tiny" id="fst-'+f.id+'" style="margin-top:3px">…</div>'+
      '</div><div class="row-end" style="gap:5px;flex-wrap:wrap;justify-content:flex-end">'+
      '<button class="btn sm ghost" data-act="file-open" data-id="'+f.id+'" style="padding:6px 9px;font-size:11.5px">'+(fIsPdf(f)?'افتح':'نزّل الملف')+'</button>'+
      '<button class="btn sm ghost" data-act="file-del" data-id="'+f.id+'" style="padding:6px 9px;font-size:11.5px;color:#b42318">حذف</button>'+
      '</div></div>';
  }).join('')+'</div>';
  if(del.length)h+='<div class="card tight"><div class="tiny muted" style="margin-bottom:6px">ملفات محذوفة ('+del.length+')</div>'+del.map(function(d){
    return '<div class="row"><div class="row-main"><div class="row-title" style="font-size:13px">'+esc(d.f.name||'')+'</div>'+
      '<div class="row-sub tiny">'+fSize(d.f.size)+'</div></div><div class="row-end">'+
      '<button class="btn sm ghost" data-act="file-restore" data-id="'+d.id+'" style="padding:6px 10px;font-size:12px">رجّع</button></div></div>';
  }).join('')+'</div>';
  setTimeout(function(){fs.forEach(function(f){fStateText(f)});},120);
  return h;
}
"""
rep("function tabTasks(p){", code + "\nfunction tabTasks(p){")

# ---------- 5. handlers ----------
rep("""  if(act==='item-del'){""",
"""  if(act==='file-add'){
    var _fi=document.getElementById('file-input');
    if(_fi){_fi.value='';_fi.click()}
    return;
  }
  if(act==='file-open'){
    var _fo=byId(S.files,id);
    if(!_fo){toast('الملف مش موجود');return}
    var _rowEl=document.getElementById('fst-'+_fo.id);
    fLocalGet(_fo.id).then(function(b){
      if(b)return b;
      if(!audOnline()){toast('الملف محتاج نت عشان يتنزّل');return null}
      if(_rowEl)_rowEl.textContent='بينزل…';
      return fDownload(_fo,function(i,n){if(_rowEl)_rowEl.textContent='بينزل '+arNum(i)+' من '+arNum(n)});
    }).then(function(b){
      if(!b)return;
      fStateText(_fo);
      if(fIsPdf(_fo)){
        var u=URL.createObjectURL(b);
        try{window.open(u,'_blank')}catch(e){}
        setTimeout(function(){try{URL.revokeObjectURL(u)}catch(e){}},300000);
        toast('الملف اتفتح');
      }else{
        fSaveBlob(b,_fo.name||'ملف');
        toast('الملف نزل على الجهاز — افتحه من الملفات في برنامج التصميم');
      }
    }).catch(function(){toast('مقدرناش ننزّل الملف — اتأكد من النت');if(_rowEl)_rowEl.textContent='';});
    return;
  }
  if(act==='file-del'){
    var _fd=byId(S.files,id);
    if(!_fd)return;
    openSheet('حذف ملف',
      '<div class="card tight" style="line-height:1.9"><div style="font-weight:800">'+esc(_fd.name||'')+'</div>'+
      '<div class="tiny muted">'+fSize(_fd.size)+'</div>'+
      '<div class="tiny" style="margin-top:8px">الملف هيتشال من القائمة ويروح «محذوف»، وتقدر ترجّعه في أي وقت.</div></div>'+
      '<div style="display:flex;gap:8px;margin-top:10px"><button class="btn" style="flex:1;background:#b42318" data-act="file-del-yes" data-id="'+_fd.id+'">حذف</button>'+
      '<button class="btn soft" style="flex:1" data-act="close-sheet">إلغاء</button></div>');
    return;
  }
  if(act==='file-del-yes'){
    var _fx=byId(S.files,id);
    if(_fx){
      var _ix=(S.files||[]).indexOf(_fx);
      S.filesDel=S.filesDel||[];
      S.filesDel.push({id:_fx.id,f:JSON.parse(JSON.stringify(_fx)),idx:_ix,at:Date.now()});
      S.files.splice(_ix,1);save();closeSheet();render(true);toast('الملف راح «محذوف»');
    }
    return;
  }
  if(act==='file-restore'){
    var _dr2=(S.filesDel||[]).filter(function(x){return x.id===id})[0];
    if(_dr2){
      S.files.splice(Math.max(0,Math.min(num(_dr2.idx),S.files.length)),0,JSON.parse(JSON.stringify(_dr2.f)));
      S.filesDel=(S.filesDel||[]).filter(function(x){return x.id!==id});
      save();render(true);toast('رجّع الملف');
    }
    return;
  }
  if(act==='item-del'){""")

# ---------- 6. file input change -> upload ----------
rep("""document.addEventListener('click',function(e){""",
"""document.addEventListener('change',function(e){
  var t=e.target;
  if(!t||t.id!=='file-input')return;
  var fs=[].slice.call(t.files||[]);
  if(!fs.length)return;
  var p=null;
  try{var r=parseHash();p=r&&r.screen==='project'?byId(S.projects,r.id):null}catch(err){}
  if(!p){toast('افتح المشروع الأول');return}
  fs.forEach(function(file){
    if(file.size>FMAX){toast('«'+file.name+'» أكبر من الحد — أقصى حجم ١٥ ميجا');return}
    var go=function(){
      var fr=new FileReader();
      fr.onload=function(){
        var buf=fr.result;
        fHash(buf).then(function(hash){
          var dup=(S.files||[]).filter(function(x){return x&&x.projectId===p.id&&x.hash===hash})[0];
          if(dup){toast('الملف ده موجود بالفعل: '+dup.name);return}
          var rec={id:uid('fl'),projectId:p.id,name:file.name,size:file.size,type:file.type||fExt(file.name),hash:hash,at:Date.now(),by:(V.nameOf&&V.nameOf())||'',chunks:0};
          S.files.push(rec);
          fLocalPut(rec.id,new Blob([buf],{type:rec.type}));
          save();render(true);
          toast('بيرفع الملف…');
          fUpload(rec,new Blob([buf],{type:rec.type}),function(i,n){
            var el=document.getElementById('fst-'+rec.id);
            if(el)el.textContent='بيرفع '+arNum(i)+' من '+arNum(n);
          }).then(function(){save();toast('الملف اترفع واتحفظ على الجهاز');render(true)})
            .catch(function(){toast('الرفع محتاج نت — الملف محفوظ على الجهاز وهينرفع لما النت يرجع')});
        });
      };
      fr.readAsArrayBuffer(file);
    };
    if(file.size>FWARN&&/Mobi|Android|iPhone/i.test(navigator.userAgent||'')){
      openSheet('ملف كبير',
        '<div class="tiny" style="line-height:2">«'+esc(file.name)+'» حجمه '+fSize(file.size)+'. رفعه على بيانات الموبايل هياخد وقت. تحب تكمّل؟</div>',
        function(){closeSheet();go();return true},'ارفع','إلغاء');
    }else go();
  });
},true);
document.addEventListener('click',function(e){""")

io.open(p, 'w', encoding='utf-8').write(s)
for i, tag in enumerate(re.findall(r'<script[^>]*>(.*?)</script>', s, re.S)):
    io.open('/tmp/n%d.js' % i, 'w', encoding='utf-8').write(tag)
print('patched')
