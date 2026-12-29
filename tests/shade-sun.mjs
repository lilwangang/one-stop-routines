import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
const browser = await chromium.launch();
try {
  for (const [mode,expected] of [['dawn','Dawn sensor'],['sunrise','Sunrise'],['motion',''],['other',''],['member',''],['fake','']]) {
    const p = await browser.newPage({viewport:{width:390,height:844}});
    await p.addScriptTag({path:'custom_components/one_stop_routines/one-stop-cards.js'});
    const result = await p.evaluate(async mode => {
      const card = document.createElement('one-stop-shade-card');
      card.setConfig({entities:['cover.test'],show_routines:true});
      const names=['sensor.sun_next_dawn','sensor.sun_next_dusk'];
      const triggers=names.map((key,i)=>({trigger:'state',id:String(i),entity_id:[key]}));
      if(mode==='motion') triggers[0].entity_id=['binary_sensor.motion'];
      if(mode==='sunrise') triggers[0]={trigger:'sun.sunrise',id:'0'};
      const config={id:'test',alias:'Room schedule',triggers,actions:[{choose:triggers.map(({id})=>({conditions:[{condition:'trigger',id:[id]}],sequence:[{action:id==='0'?'cover.open_cover':'cover.close_cover',target:{area_id:mode==='other'?'other':'room'}}]}))}]};
      const states={}, entities={'cover.test':{area_id:'room'}};
      for(const key of names){entities[key]={platform:mode==='fake'?'other':'sun'};states[key]={entity_id:key,state:"2026-12-30T12:00:00Z",attributes:{device_class:'timestamp'}};}
      states['cover.test']={entity_id:'cover.test',state:'closed',attributes:{supported_features:15}};
      states['automation.test']={entity_id:'automation.test',state:'on',attributes:{id:'test',friendly_name:config.alias}};
      card.hass={states,entities,connection:{},config:{components:['one_stop_routines']},user:{is_admin:mode!=='member',id:'test'},callWS:async m=>{if(m.op==='list')return [];if(m.type==='automation/config')return {config};throw Error(m.type)}};
      document.body.append(card);
      const wait=()=>new Promise(r=>setTimeout(r,100));await wait();card.shadowRoot.querySelector('[data-schedule]').click();await wait();
      const d=document.querySelector('one-stop-routines').shadowRoot.querySelector('dialog[open]');
      return [...d.querySelectorAll('.entry')].map(e=>e.innerText);
    },mode);
    assert.equal(result.length,expected?1:0,mode);
    if(expected)assert.ok(result[0].includes(expected)&&result[0].includes('Dusk sensor'),result[0]);
    await p.close();console.log(mode,'passed');
  }
} finally {await browser.close()}
