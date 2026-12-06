import {buildYear} from './year.mjs';

const fold=value=>String(value??'').normalize('NFD').replace(/\p{M}/gu,'').toLowerCase().trim();
const compact=value=>fold(value).replace(/[\s-]+/g,'');
export function matcher(query,field,register){
  const text=fold(query), words=text.split(/\s+/);
  return row=>{
    if(register && row[1]!==register)return false;
    if(!text)return true;
    if(field==='official')return Boolean(compact(text)) && compact(row[2])===compact(text);
    if(field==='imo'){
      const id=compact(text).replace(/^imo/,'');
      return Boolean(id) && compact(row[3])===id;
    }
    const value=field==='port'?row[5]:field==='name'?(row[0]===row[2]?'':row[0]):
      [row[0],row[1],row[2],row[3],buildYear(row[4]),...row.slice(5)].join(' ');
    const haystack=fold(value);
    return words.every(word=>haystack.includes(word)) ||
      (!field && /^imo[\s-]*\d+$/.test(text) && compact(text).slice(3)===compact(row[3]));
  };
}
