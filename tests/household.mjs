import { chromium } from 'playwright-core';
import assert from 'node:assert/strict';
const browser = await chromium.launch();
try {
  const p = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const errors = [];
  p.on('pageerror', (e) => errors.push(e.message));
  await p.addScriptTag({ path: 'custom_components/one_stop_routines/one-stop-cards.js' });
  for (const admin of [false, true])
    await p.evaluate(async (admin) => {
      const c = document.createElement('one-stop-shade-card');
      document.body.append(c);
      c.setConfig({ entities: ['cover.example'], show_routines: true });
      const st = { entity_id: 'automation.example', state: 'on', attributes: { id: 'example', current: 0 } };
      const config = {
        id: 'example',
        alias: 'Example',
        triggers: [{ trigger: 'time', at: '09:00:00' }],
        conditions: [],
        actions: [{ action: 'cover.open_cover', target: { entity_id: 'cover.example' } }],
      };
      let changed = false,
        shared = false;
      c.hass = {
        user: { id: 'test', is_admin: admin },
        config: { components: ['one_stop_routines'] },
        connection: {},
        states: {
          'automation.example': st,
          'cover.example': {
            entity_id: 'cover.example',
            state: 'closed',
            attributes: { supported_features: 15 },
          },
        },
        callWS: async ({ type, op, args }) => {
          if (admin && type === 'automation/config') return { config };
          if (type !== 'one_stop_routines/request') throw Error(type);
          if (op === 'list')
            return [{ config, state: st.state, entity: st.entity_id, revision: 'first', shared }];
          if (
            !admin &&
            op === 'edit' &&
            args.key === 'example' &&
            args.revision === 'first' &&
            args.changes.at === '11:30:00'
          ) {
            changed = true;
            config.triggers[0].at = args.changes.at;
            return true;
          }
          if (admin && op === 'share' && args.key === 'example') {
            shared = args.shared;
            return true;
          }
          throw Error('unexpected operation');
        },
      };
      const wait = () => new Promise((r) => setTimeout(r, 65));
      await wait();
      c.shadowRoot.querySelector('[data-schedule]').click();
      await wait();
      const d = document.querySelector('one-stop-routines')?.shadowRoot.querySelector('dialog[open]');
      if (!d) throw Error('missing popup');
      const tap = async (a) => {
        const b = d.querySelector(`[data-a="${a}"]`);
        if (!b) throw Error(a + ' ' + d.innerText);
        b.click();
        await wait();
      };
      await tap('slot:0');
      if (admin) {
        await tap('share');
        if (!shared) throw Error('not shared');
        await tap('slot:0');
        await tap('share');
        if (shared) throw Error('not revoked');
      } else {
        if (d.querySelector('[data-a=share]')) throw Error('admin control');
        d.querySelector('[type=time]').value = '11:30';
        await tap('review4');
        await tap('apply');
        if (!changed || !d.innerText.includes('11:30')) throw Error(d.innerText);
      }
      await tap('close');
      c.remove();
    }, admin);
  assert.deepEqual(errors, []);
  console.log('member editing, admin sharing and revocation passed');
} finally {
  await browser.close();
}
