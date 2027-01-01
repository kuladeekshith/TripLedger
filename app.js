'use strict';
const $=id=>document.getElementById(id);
const money=p=>new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',minimumFractionDigits:2,maximumFractionDigits:2}).format(p/100);
const cats=['Tickets','Food','Transport','Hotel','Shopping','Bills','Other'];
let data={title:'Our Trip',people:[],expenses:[]}, editing=null, busy=false, requestNumber=0, appliedNumber=0;
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function button(text,cls,fn){const b=el('button',cls,text);b.type='button';b.addEventListener('click',fn);return b;}
function empty(parent,text){parent.append(el('div','empty',text));}
function today(){const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');}
async function api(path,method='GET',body){const options={method,cache:'no-store'};if(method!=='GET'){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(body||{});}const r=await fetch(path,options);const d=await r.json();if(!r.ok){if(r.status===401)showLogin();throw new Error(d.error||'Request failed');}return d;}
function showLogin(){$('app').classList.add('hidden');$('login').classList.remove('hidden');}
function showApp(){$('login').classList.add('hidden');$('app').classList.remove('hidden');}
let timer;
function notice(text,error=false){clearTimeout(timer);$('notice').textContent=text;$('notice').className=error?'error':'';timer=setTimeout(()=>{$('notice').textContent='';},5500);}
async function refresh(){const n=++requestNumber;try{const next=await api('/api/data');if(n<appliedNumber)return;appliedNumber=n;data=next;showApp();render();$('sync').textContent='Last synced '+new Date().toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'});}catch(e){$('sync').textContent='Offline / not synced — retrying';if($('app').classList.contains('hidden')&&$('login').classList.contains('hidden')){showApp();notice(e.message,true);}}}
async function action(fn,message){if(busy)return false;busy=true;try{await fn();await refresh();notice(message);return true;}catch(e){notice(e.message,true);return false;}finally{busy=false;}}
function render(){const total=data.expenses.reduce((s,e)=>s+e.paise,0),paid=new Map(data.people.map(p=>[p.id,0]));for(const e of data.expenses)paid.set(e.person_id,(paid.get(e.person_id)||0)+e.paise);$('tripTitle').textContent=data.title;document.title=data.title+' · TripLedger';$('total').textContent=money(total);$('countPeople').textContent=data.people.length;$('countExpenses').textContent=data.expenses.length;$('average').textContent=money(data.people.length?Math.round(total/data.people.length):0);
const names=$('names');names.replaceChildren();for(const p of data.people){const o=el('option');o.value=p.name;names.append(o);}const people=$('peopleList');people.replaceChildren();if(!data.people.length)empty(people,'Add members or record your first payment.');for(const p of data.people){const sum=paid.get(p.id),line=el('div','line'),info=el('div','person-info');info.append(el('strong','',p.name),el('div','sub',data.expenses.filter(e=>e.person_id===p.id).length+' payment(s)'));const right=el('div','money-group');right.append(el('strong','',money(sum)));if(!data.expenses.some(e=>e.person_id===p.id))right.append(button('Remove','secondary small-btn danger',()=>{if(confirm('Remove '+p.name+' from the group?'))action(()=>api('/api/people/'+p.id,'DELETE'),'Member removed.');}));line.append(info,right);people.append(line);}
const breakdown=$('categories');breakdown.replaceChildren();if(!total)empty(breakdown,'Category totals will appear here.');for(const cat of cats){const sum=data.expenses.filter(e=>e.category===cat).reduce((s,e)=>s+e.paise,0);if(!sum)continue;const line=el('div','cat-line'),head=el('div','cat-head');head.append(el('span','',cat),el('strong','',money(sum)));const p=el('progress','category-progress');p.max=total;p.value=sum;p.setAttribute('aria-label',cat+' share');line.append(head,p);breakdown.append(line);}renderHistory();renderSettlement(total,paid);renderTripDetails();}
function renderHistory(){const box=$('history'),q=$('search').value.toLowerCase().trim(),cat=$('filter').value;box.replaceChildren();const items=data.expenses.filter(e=>(!cat||cat===e.category)&&(!q||[e.person,e.item,e.category,e.notes,e.day].join(' ').toLowerCase().includes(q)));if(!items.length){empty(box,data.expenses.length?'No expenses match your search.':'No expenses yet. Record your first payment above.');return;}for(const e of items){const row=el('div','expense'),info=el('div');info.append(el('div','expense-title',e.item),el('div','sub',e.person+' · '+e.category));if(e.notes)info.append(el('div','sub',e.notes));const date=el('div','sub date-cell',e.day.split('-').reverse().join('/')),amount=el('div','amount',money(e.paise)),actions=el('div','expense-actions');actions.append(button('Edit','secondary small-btn',()=>edit(e)),button('Delete','secondary small-btn danger',()=>{if(confirm('Delete '+e.item+' ('+money(e.paise)+')?'))action(()=>api('/api/expenses/'+e.id,'DELETE'),'Expense deleted.');}));row.append(info,date,amount,actions);box.append(row);}}
function renderSettlement(total,paid){const box=$('settlements');box.replaceChildren();const n=data.people.length;if(!n||!total){empty(box,'Add members and expenses to calculate the split.');return;}const base=Math.floor(total/n),extra=total%n;const creditors=[],debtors=[];data.people.forEach((p,i)=>{const balance=paid.get(p.id)-base-(i<extra?1:0);if(balance>0)creditors.push({name:p.name,balance});if(balance<0)debtors.push({name:p.name,balance:-balance});});let i=0,j=0;while(i<debtors.length&&j<creditors.length){const a=debtors[i],b=creditors[j],v=Math.min(a.balance,b.balance),row=el('div','line');row.append(el('span','settle-name',a.name+' → '+b.name),el('strong','positive',money(v)));box.append(row);a.balance-=v;b.balance-=v;if(!a.balance)i++;if(!b.balance)j++;}if(!box.childNodes.length)empty(box,'Everyone has paid their equal share.');}
function reset(){editing=null;$('expenseForm').reset();$('day').value=today();$('formTitle').textContent='New expense';$('save').textContent='+ Save expense';$('cancel').classList.add('hidden');}
function edit(e){editing=e.id;$('person').value=e.person;$('item').value=e.item;$('category').value=e.category;$('amount').value=(e.paise/100).toFixed(2);$('day').value=e.day;$('notes').value=e.notes;$('formTitle').textContent='Edit expense';$('save').textContent='Save changes';$('cancel').classList.remove('hidden');$('expenseForm').scrollIntoView({behavior:'smooth',block:'start'});$('person').focus({preventScroll:true});}
$('expenseForm').addEventListener('submit',async ev=>{ev.preventDefault();if(busy)return;const payload={person:$('person').value,item:$('item').value,category:$('category').value,amount:$('amount').value,day:$('day').value,notes:$('notes').value},id=editing;$('save').disabled=true;const ok=await action(()=>api('/api/expenses'+(id?'/'+id:''),id?'PUT':'POST',payload),id?'Expense updated.':'Expense saved.');$('save').disabled=false;if(ok)reset();});
$('cancel').addEventListener('click',reset);$('peopleForm').addEventListener('submit',async ev=>{ev.preventDefault();if(await action(()=>api('/api/people','POST',{name:$('newPerson').value}),'Member added.'))$('newPerson').value='';});
$('rename').addEventListener('click',()=>{const t=prompt('Trip name',data.title);if(t!==null&&t.trim())action(()=>api('/api/title','POST',{title:t}),'Trip renamed.');});
$('share').addEventListener('click',async()=>{try{await navigator.clipboard.writeText(location.origin+'/');notice('Link copied.');}catch(e){prompt('Copy this link. If it says localhost, use the server’s Wi-Fi IP instead.',location.origin+'/');}});
$('search').addEventListener('input',renderHistory);$('filter').addEventListener('change',renderHistory);
$('loginForm').addEventListener('submit',async ev=>{ev.preventDefault();try{await api('/api/login','POST',{code:$('code').value});$('code').value='';$('loginError').textContent='';await refresh();}catch(e){$('loginError').textContent=e.message;}});
const tripFields = [
  ['destination','tripDestination','Destination'],
  ['start_date','tripStart','Departure date'],
  ['end_date','tripEnd','Return date'],
  ['meeting_point','tripMeeting','Meeting point'],
  ['transport','tripTransport','Travel arrangements'],
  ['accommodation','tripAccommodation','Accommodation'],
  ['itinerary','tripItinerary','Day-wise itinerary'],
  ['notes','tripNotes','Trip notes']
];
let tripEditing = false, tripEditVersion = '';
function renderTripDetails(){
  const d = data.trip_details || {}, summary = $('tripSummary');
  summary.replaceChildren();
  const filled = tripFields.filter(([key])=>d[key]);
  if(!filled.length) empty(summary,'Add your destination, travel dates and itinerary so everyone can see the plan.');
  for(const [key,,label] of filled){
    const item = el('div','trip-detail'+(['itinerary','notes'].includes(key)?' trip-detail-wide':''));
    const value = ['start_date','end_date'].includes(key)?d[key].split('-').reverse().join('/'):d[key];
    item.append(el('div','trip-label',label),el('div','trip-value',value));
    summary.append(item);
  }
  $('editTrip').textContent = filled.length ? 'Edit details' : 'Add details';
}
function openTripEditor(){
  const d = data.trip_details || {};
  tripEditVersion = data.trip_version || '';
  for(const [key,id] of tripFields) $(id).value=d[key]||'';
  tripEditing=true;
  $('tripSummary').classList.add('hidden');
  $('editTrip').classList.add('hidden');
  $('tripForm').classList.remove('hidden');
  $('tripError').textContent='';
  $('tripDestination').focus();
}
function closeTripEditor(){
  tripEditing=false;
  $('tripForm').classList.add('hidden');
  $('tripSummary').classList.remove('hidden');
  $('editTrip').classList.remove('hidden');
  $('tripError').textContent='';
  renderTripDetails();
}
$('editTrip').addEventListener('click',openTripEditor);
$('cancelTrip').addEventListener('click',closeTripEditor);
$('tripForm').addEventListener('submit',async ev=>{
  ev.preventDefault();
  if(busy||!tripEditing) return;
  const payload={version:tripEditVersion};
  for(const [key,id] of tripFields) payload[key]=$(id).value.trim();
  if(payload.start_date&&payload.end_date&&payload.end_date<payload.start_date){
    $('tripError').textContent='Return date cannot be before departure date.';
    return;
  }
  busy=true;
  $('saveTrip').disabled=true;
  $('cancelTrip').disabled=true;
  $('tripError').textContent='';
  try{
    await api('/api/trip-details','POST',payload);
    await refresh();
    closeTripEditor();
    notice('Trip details saved.');
  }catch(e){
    $('tripError').textContent=e.message;
    await refresh();
  }finally{
    busy=false;
    $('saveTrip').disabled=false;
    $('cancelTrip').disabled=false;
  }
});
reset();(async()=>{try{const s=await api('/api/session');if(s.authenticated)await refresh();else showLogin();}catch(e){showApp();notice('Cannot connect to server. Check the link and server.',true);}})();setInterval(()=>{if(!busy&&!$('app').classList.contains('hidden'))refresh();},5000);
