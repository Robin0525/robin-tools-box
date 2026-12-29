"""Regression checks for the page adapter against isolated rich editor fixtures."""
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = (ROOT / "src/robin_mockup/extension/content.js").read_text(encoding="utf-8")
PROMPT = "把图1的设计，贴进产品。\n1、保持比例\n\n2、不要遗漏  mockup"

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(channel="chromium", headless=True)
    page = browser.new_page()
    def setup(markup):
        page.goto("about:blank")
        page.set_content('<form>' + markup + '<button type="button" data-testid="send-button">Send</button></form>')
        page.evaluate(r"""() => {
          window.chrome = {runtime:{id:'fixture',onMessage:{addListener(fn){window.adapter=fn},removeListener(){}}}};
          window.call = message => new Promise(resolve => adapter({robin:true,...message},{id:'fixture'},resolve));
          window.sends=0;
          document.querySelector('button').onclick=() => sends++;
        }""")
        page.evaluate(ADAPTER)
    def call(command, **args):
        return page.evaluate("message => window.call(message)", dict(command=command, **args))

    setup('<div id="prompt-textarea" contenteditable="true" role="textbox"></div>')
    page.evaluate(r"""() => {
      const el=document.querySelector('#prompt-textarea');
      el.addEventListener('input',event => {
        if (!event.data) return;
        setTimeout(() => el.replaceChildren(...event.data.split('\n').map(line => {
          const p=document.createElement('p');p.textContent=line;
          if(!line)p.innerHTML='<br class="ProseMirror-trailingBreak">';
          return p;
        })),150);
      });
    }""")
    assert call('fill', prompt=PROMPT)['ok']
    assert page.locator('#prompt-textarea').inner_text() != PROMPT, 'Fixture must reproduce visual paragraph spacing'
    assert call('snapshot')['value']['draft'] == PROMPT
    assert call('fill', prompt=PROMPT)['ok'], 'Refilling must replace, not append'
    assert call('send', expected=0, baseline={'user_count':0,'last_user_id':None},prompt=PROMPT)['ok']
    assert page.evaluate('sends') == 1
    page.locator('#prompt-textarea p').first.evaluate("el => el.textContent += '错误内容'")
    assert not call('send', expected=0, baseline={'user_count':0,'last_user_id':None},prompt=PROMPT)['ok']
    assert page.evaluate('sends') == 1, 'Changed prompt must never be sent'

    setup('<textarea id="prompt-textarea"></textarea>')
    assert call('fill',prompt=PROMPT.replace('\n','\r\n'))['ok']
    assert call('snapshot')['value']['draft'] == PROMPT

    setup('<div id="prompt-textarea" contenteditable="true" role="textbox"></div>')
    page.evaluate(r"""() => {
      const el=document.querySelector('#prompt-textarea');
      el.addEventListener('input',()=>setTimeout(()=>{el.textContent='缺失正文'},150));
    }""")
    rejected=call('fill',prompt=PROMPT)
    assert not rejected['ok'] and '字符' in rejected['error'], rejected
    assert page.evaluate('sends') == 0
    browser.close()
    print('PASS: rich paragraphs/blank lines, delayed editor updates, repeat replacement, CRLF textarea, missing text rejection, changed text blocks send')
