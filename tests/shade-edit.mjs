import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
const browser = await chromium.launch();
try {
  for (const mode of ['both','weekday','other-room','stale','member','running','invalid','mixed','fixed']) {
    const p = await browser.newPage({viewport:{width:390,height:844},colorScheme:'dark'});
    await p.addScriptTag({path:'custom_components/one_stop_routines/one-stop-cards.js'});
    const result = await p.evaluate(async mode=>{
      const card=document.createElement('one-stop-shade-card');
      card.setConfig({name:'Bonus Room Shade',entities:['cover.test'],show_routines:true});
      const states={},entities={'cover.test':{area_id:'room'}};
      const triggers=['dawn','dusk'].map(id=>{
        const key='sensor.sun_next_'+id;
        entities[key]={platform:'sun'};states[key]={entity_id:key,state:'2026-12-30T12:00:00Z',attributes:{device_class:'timestamp'}};
        return {trigger:'state',entity_id:[key],id,alias:id};
      });
      if(mode==='weekday')triggers[0]={id:'dawn',trigger:'sun.sunrise',options:{offset_type:'before',offset:{days:0,hours:0,minutes:0,seconds:0}}};
      if(mode==='fixed')triggers.forEach((t,i)=>triggers[i]={trigger:'time',at:i?'22:00:00':'07:00:00',id:t.id});
      const choose=triggers.map(({id},i)=>({conditions:[{condition:'trigger',id:[id]}],sequence:[{action:i?'cover.close_cover':'cover.open_cover',target:{area_id:i&&mode==='other-room'?'other':'room'},data:{},metadata:{}}]})).reverse();
      if(mode==='weekday')choose[1].conditions.push({condition:'time',weekday:['mon','tue','wed','thu','fri']});
      if(mode==='mixed')choose[0].sequence.push({action:'light.turn_on',target:{area_id:'room'}});
      const orig={id:'test',alias:'Bonus room shades',triggers,actions:[{choose}],conditions:[],mode:'single'};
      let saved=structuredClone(orig),writes=0;
      states['cover.test']={entity_id:'cover.test',state:'closed',attributes:{supported_features:15}};
      states['automation.test']={entity_id:'automation.test',state:'on',attributes:{id:'test',friendly_name:orig.alias,current:mode==='running'?1:0}};
      card.hass={states,entities,areas:{room:{name:'Bonus Room'}},connection:{},config:{components:['one_stop_routines']},user:{is_admin:mode!=='member',id:'test'},callWS:async m=>{
        if(m.op==='list')return [];if(m.type==='automation/config')return {config:structuredClone(saved)};
        if(m.type==='validate_config')return {triggers:{valid:mode!=='invalid'},actions:{valid:true},conditions:{valid:true}};throw Error(m.type);
      },callApi:async(method,path,next)=>{
        if(path==='states')return Object.values(states);
        if(path!=='config/automation/config/test')throw Error(path);
        if(method==='GET')return mode==='stale'?{...saved,alias:'changed'}:structuredClone(saved);
        if(method!=='POST')throw Error(method);writes++;saved={id:'test',...structuredClone(next)};
      }};
      document.body.append(card);const wait=()=>new Promise(r=>setTimeout(r,90));await wait();
      card.shadowRoot.querySelector('[data-schedule]').click();await wait();
      const d=document.querySelector('one-stop-routines').shadowRoot.querySelector('dialog[open]');
      if(mode==='member')return !d.querySelector('.entry');
      const tap=async a=>{const el=d.querySelector(`[data-a="${a}"]`);if(!el)throw Error(a+' missing: '+d.innerText);el.click();await wait()};
      await tap('info:0');
      if(['other-room','mixed'].includes(mode))return !d.querySelector('[data-a="review4"]');
      if(!d.innerText.includes('Open shades')||!d.innerText.includes('Close shades'))throw Error(d.innerText);
      if(d.scrollWidth>d.clientWidth+1)throw Error('overflow');
      await tap('pair:0:time');d.querySelector('input[type=time]').value='08:35';
      if(mode==='both'){await tap('pair:1:time');d.querySelectorAll('input[type=time]')[1].value='21:20'}
      await tap('review4');await tap('revise');await tap('review4');await tap('apply');
      if(['running','invalid','stale'].includes(mode))return writes===0;
      return writes===1&&JSON.stringify(saved.actions)===JSON.stringify(orig.actions)&&saved.triggers[0].id==='dawn'&&saved.triggers[0].at==='08:35:00'&&(mode==='both'?saved.triggers[1].at==='21:20:00':JSON.stringify(saved.triggers[1])===JSON.stringify(orig.triggers[1]));
    },mode);
    assert.ok(result,mode);await p.close();console.log(mode,'passed');
  }
} finally {await browser.close()}
