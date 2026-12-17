export default function({parentElement,data,setTriggerValue}){
 const root=parentElement.querySelector('#desk')
 const $=q=>root.querySelector(q)
 const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
 const num=(v,d=1)=>v==null?'–':v.toLocaleString('nb-NO',{minimumFractionDigits:d,maximumFractionDigits:d})
 const sign=(v,suffix='%',k=100)=>v==null?'–':(v>0?'+':'')+num(v*k)+suffix
 const tone=v=>v>0?'up':v<0?'down':''
 const opts=a=>a.map(v=>'<option>'+esc(v)+'</option>').join('')
 function spark(p,w=86,h=32){
   if(!p||p.length<2)return '–'
   const lo=Math.min(...p),range=Math.max(...p)-lo||1
   const pts=p.map((v,i)=>(i*w/(p.length-1)).toFixed(1)+','+(h-3-(v-lo)/range*(h-6)).toFixed(1)).join(' ')
   return '<svg aria-hidden="true" class="'+tone(p.at(-1)-p[0])+'" width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'"><polygon points="0,'+h+' '+pts+' '+w+','+h+'" fill="currentColor" opacity=".07"/><polyline fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" points="'+pts+'"/></svg>'
 }
 const idx=data.idx[0],day=data.rows.map(r=>r.day).filter(Boolean).sort().at(-1)
 const stamp=d=>d?d.split('-').reverse().join('.'):'–'
 const venues=[...new Set(data.rows.map(r=>r.venue))]
 const indexCard=idx?'<div class="index"><div><small>'+esc(idx.name)+' · 3 mnd.</small><strong>'+num(idx.line.at(-1),2)+'</strong><span class="'+tone(idx.line.at(-1)-idx.line[0])+'">'+sign(idx.line.at(-1)/idx.line[0]-1)+'</span></div>'+spark(idx.line,140,56)+'</div>':''
 root.innerHTML='<header><div><div class="key">'+esc(venues.length===1?venues[0]:'Markedssøk')+'</div><h1>Signaler</h1><div class="sub" style="max-width:none;white-space:normal">'+esc(data.source)+' · Siste sluttkurs '+esc(stamp(day))+' · '+data.rows.filter(r=>r.action!=="Mangler data").length+' av '+data.total+' vurdert</div></div>'+indexCard+'</header>'+
 '<div class="tools"><input id="query" aria-label="Søk" placeholder="Søk etter selskap eller ticker"><select id="venue" aria-label="Markedsplass">'+opts(['Alle markedsplasser',...venues])+'</select><select aria-label="Prognoseperiode" id="window">'+Object.entries(data.windows).map(([k,v])=>'<option value="'+k+'">Prognose · '+esc(v)+'</option>').join('')+'</select><button class="build">Bygg portefølje →</button></div>'+
 '<div class="tabs" role="group" aria-label="Filtrer på signal"></div><div class="meta"><select aria-label="Sortering" id="sort">'+opts(['Signalstyrke','Oppgang','Avkastning','Mot indeks','Nyhetspoeng','Lavest risiko','Navn A–Å'])+'</select><label><input id="liquid" type="checkbox">Min. 1 mill. kr omsatt per dag</label><span id="count"></span></div>'+
 '<div class="wrap"><table><thead><tr><th>Aksje</th><th>Signal</th><th>Kurs</th><th class="extra">3 mnd.</th><th>Oppgang</th><th class="wide">Est. avk.</th><th class="medium">Mot indeks</th><th class="extra">Risiko</th></tr></thead><tbody></tbody></table></div><div class="meta" id="help"></div>'
 $('#window').value='21'
 let filter='Alle'
 $('.build').onclick=()=>setTriggerValue('build',true)
 function draw(){
   const q=$('#query').value.trim().toLowerCase(),h=$('#window').value,sort=$('#sort').selectedIndex
   const group=data.rows.filter(r=>(r.name+' '+r.s).toLowerCase().includes(q)&&(!$('#venue').selectedIndex||r.venue===$('#venue').value)&&(!$('#liquid').checked||r.turnover>=1e6))
   const est=r=>r.windows?.[h]||{}
   const actions=['Alle','Kjøp','Hold','Selg','Mangler data']
   $('.tabs').innerHTML=actions.map(x=>'<button aria-pressed="'+(x===filter)+'" class="'+(x===filter?'active':'')+'">'+x+'<b>'+(x==='Alle'?group.length:group.filter(r=>r.action===x).length)+'</b></button>').join('')
   $('.tabs').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{filter=actions[i];draw()})
   const rows=group.filter(r=>filter==='Alle'||r.action===filter)
   const value=r=>[r.action==='Mangler data'?null:filter==='Selg'?-r.score:r.score,est(r).up,est(r).ret,est(r).excess,r.news,r.grade==null?null:-r.grade][sort]??-Infinity
   rows.sort((a,b)=>sort===6?a.name.localeCompare(b.name,'nb'):(value(b)-value(a)||a.s.localeCompare(b.s)))
   $('#count').textContent=rows.length+' treff · '+rows.filter(r=>est(r).n).length+' med estimat'
   $('#help').textContent='Velg en rad for detaljer. Signal vurderes på nytt etter 5 handelsdager. Prognose for '+data.windows[h]+' før kostnader. Grå søyle betyr svak teststøtte. Gruppe betyr felles estimat. Hold og selg gjelder hvis du eier aksjen.'
   function cells(r){
     const f=est(r),p=f.up==null?null:Math.round(f.up*100)
     return '<tr class="main" tabindex="0" aria-expanded="false"><td><div class="stock"><em>›</em><div>'+esc(r.s.replace(/\.OL$/,''))+'<div class="sub">'+esc(r.name)+'</div></div></div></td><td><span class="badge '+({Kjøp:'buy',Hold:'hold',Selg:'sell'}[r.action]||'')+'">'+esc(r.action)+'</span></td><td>'+num(r.price,r.price<1?3:2)+'<small class="'+tone(r.change)+'">'+sign(r.change)+'</small></td><td class="extra">'+spark(r.line)+'</td><td><div class="line">'+(p==null?'–':'<span class="bar"><i class="'+(f.supported?'good':'')+'" style="width:'+p+'%"></i></span>'+p+' %')+'</div>'+(f.n&&!f.personal?'<small>Gruppe</small>':'')+'</td><td class="wide '+tone(f.ret)+'">'+sign(f.ret)+'</td><td class="medium '+tone(f.excess)+'">'+sign(f.excess,' pp')+'</td><td class="extra">'+esc(r.risk||'–')+'</td></tr>'
   }
   $('tbody').innerHTML=rows.map(cells).join('')||'<tr><td colspan="8"><div class="empty">Ingen treff. Prøv et annet søk eller velg Alle.</div></td></tr>'
   $('.wrap').scrollTop=0
   $('tbody').querySelectorAll('tr.main').forEach((tr,i)=>{
     const r=rows[i],f=est(r)
     tr.onclick=()=>{
       const open=tr.classList.toggle('open')
       tr.setAttribute('aria-expanded',open)
       tr.querySelector('em').textContent=open?'⌄':'›'
       if(!open){tr.nextElementSibling.remove();return}
       const extra=document.createElement('tr')
       const stats=f.n?'Oppgang '+num(f.up*100,0)+' % · Est. avkastning '+sign(f.ret)+' · Mot '+esc(r.benchmark)+' '+sign(f.excess,' pp')+'<br>'+(f.personal?'Egen historikk og gruppe':'Kun gruppe')+' · '+f.own+' egne av '+f.n+' perioder · '+f.tests+' tester · '+(f.supported?'Bedre Brier-score enn grunnraten':'Svak teststøtte')+' · Prognoseavvik '+sign(f.bias,' pp')+'<br>Avkastning og indeksestimat er utforskende.':'For lite sammenlignbar historikk. Prøv kortere horisont eller lengre kurshistorikk.'
       extra.innerHTML='<td colspan="8"><div class="detail"><div class="note"><b>'+esc(r.name)+' · '+esc(r.venue)+' · '+esc(r.ccy)+' · '+esc(stamp(r.day))+'</b><br>'+esc(r.reason)+' · Risiko '+esc(r.risk||'–')+'<br>'+stats+'<br>RSI '+num(r.rsi,0)+' · Mot sektor (3 mnd.) '+sign(r.peer)+' · Nyheter '+sign(r.news,' poeng',1)+' '+esc(r.drivers.join(', '))+'</div>'+(r.day?'<button>Åpne analyse →</button>':'')+'</div></td>'
       tr.after(extra)
       const btn=extra.querySelector('button')
       if(btn)btn.onclick=()=>setTriggerValue('detail',r.s)
     }
     tr.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tr.click()}}
   })
 }
 root.querySelectorAll('select,input').forEach(c=>c.oninput=draw)
 draw()
}
