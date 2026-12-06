import {buildYear} from './year.mjs';
const $=id=>document.getElementById(id);
import {matcher} from './match.mjs';
const params=new URLSearchParams(location.search);
async function start(){
  const response=await fetch(new URL('./records.json',import.meta.url));
  if(!response.ok)throw new Error('Source capture unavailable');
  const data=await response.json(),query=$('query'),facet=$('facet'),field=$('field');
  field.value=params.get('field')||'';
  if(field.selectedIndex<0)field.value='';
  const labels=[...new Set(data.rows.map(r=>String(r[data.facet]??'')).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'en',{numeric:true}));
  for(const label of labels)facet.add(new Option(label,label));
  const chosen=params.get('facet')??data.default;facet.value=labels.includes(chosen)?chosen:'';
  query.value=params.get('q')||'';
  let found=[],page=0;
  function draw(){
    const body=$('rows');body.replaceChildren();
    for(const row of found.slice(page*35,(page+1)*35)){
      const tr=document.createElement('tr');
      row.forEach((v,i)=>{
        if(i===data.link)return;
        const td=document.createElement('td');
        td.dataset.label=data.columns[i];
        if(data.columns[i]==='Year built'){
          if(v)td.title='Register value '+v;
          td.textContent=buildYear(v)||'—';
        }
        else if(i===2&&v){
          const link=document.createElement('a');
          link.href='?'+new URLSearchParams({field:'official',q:v});
          link.textContent=v;link.setAttribute('aria-label','Look up official number '+v);td.append(link);
        }
        else if(i===0&&data.link!=null&&/^https:\/\//i.test(row[data.link])){const a=document.createElement('a');a.href=row[data.link];a.textContent=v;td.append(a);}
        else td.textContent=v===''||v==null?'—':String(v);
        tr.append(td);
      });body.append(tr);
    }
    $('status').textContent=found.length?found.length.toLocaleString('en-CA')+(found.length===1?' match':' matches')+' · Showing '+(page*35+1)+'–'+Math.min((page+1)*35,found.length):'No records match. Check the register and search field, or clear the filters and try part of a vessel name.';
    $('prev').disabled=(page===0);$('next').disabled=((page+1)*35>=found.length);
  }
  function search(update){
    found=data.rows.filter(matcher(query.value,field.value,facet.value));
    page=0;
    if(update){const u=new URL(location.href);for(const [k,v] of [['q',query.value.trim()],['facet',facet.value],['field',field.value]]){if(v)u.searchParams.set(k,v);else u.searchParams.delete(k);}history.replaceState(null,'',u);}
    draw();
  }
  $('filters').onsubmit=e=>{e.preventDefault();search(true);};facet.onchange=field.onchange=()=>search(true);
  $('clear').onclick=()=>{query.value='';facet.value='';field.value='';search(true);};
  $('prev').onclick=()=>{page--;draw();$('status').focus();};$('next').onclick=()=>{page++;draw();$('status').focus();};
  search(false);
}
start().catch(()=>{$('status').textContent='The full index could not be loaded. The saved example remains available.';});
