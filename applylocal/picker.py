"""Temporary, click-blocking field selection; output contains semantic locators only."""

import time

from .engine import Engine
from .inventory import locate
from .sources import empty_profile

INSTALL = r"""() => {
 if(window.__formLocalPicker) window.__formLocalPicker.cleanup();
 const state = {result:null, cancel:false};
 const banner=document.createElement('div');
 banner.textContent='FormLocal: click a form field to select it. Escape cancels. No values will change.';
 Object.assign(banner.style,{position:'fixed',top:'0',left:'0',right:'0',padding:'14px',background:'#17243b',color:'white',font:'14px system-ui',zIndex:'2147483647',pointerEvents:'none'});
 document.documentElement.append(banner);
 const normalize=s=>(s||'').trim().replace(/\s+/g,' ');
 const text=e=>normalize(e?.textContent);
 const ids=(e,v)=>(v||'').split(/\s+/).filter(Boolean).map(id=>text(e.getRootNode().getElementById(id))).join(' ');
 const name=e=>e.getAttribute('aria-label')||ids(e,e.getAttribute('aria-labelledby'))||Array.from(e.labels||[]).map(text).join(' ')||e.getAttribute('title')||'';
 const block=e=>{e.preventDefault();e.stopImmediatePropagation()};
 const click=e=>{
   block(e);
   let target=e.composedPath().find(n=>n.matches?.('input,select,textarea,[role="textbox"],[role="combobox"],[role="checkbox"],[role="radio"],[contenteditable="true"]'));
   if(!target){const label=e.composedPath().find(n=>n.tagName==='LABEL');target=label?.control}
   if(!target)return;
   if(['submit','button','reset','image','password','file','hidden'].includes(target.type)||target.disabled||target.readOnly||target.getAttribute('aria-disabled')==='true'){
     state.result={error:'Choose an editable form field. Passwords, files and action controls are excluded.'};return;
   }
   const fieldName=normalize(name(target));
   if(!fieldName){state.result={error:'This field has no accessible name. Use a reviewed advanced role mapping or ask the site owner to label it.'};return}
   let scope=null,g=target.parentElement||target.getRootNode().host;
   while(g){
     if(g.matches('fieldset,[role="group"],[role="region"],[role="dialog"]')){
       const label=normalize(name(g)||(g.tagName==='FIELDSET'?text(g.querySelector('legend')):''));
       if(label){scope={role:g.getAttribute('role')||'group',name:label};break}
     }
     g=g.parentElement||g.getRootNode().host;
   }
   const spec={by:'label',name:fieldName};if(scope)spec.scope=scope;
   state.element=target;state.result={locator:spec};
 };
 const key=e=>{if(e.key==='Escape'){block(e);state.cancel=true}else block(e)};
 const events=['pointerdown','pointerup','mousedown','mouseup','dblclick','contextmenu','submit','beforeinput','input','change'];
 for(const type of events)window.addEventListener(type,block,true);
 window.addEventListener('click',click,true);window.addEventListener('keydown',key,true);
 state.cleanup=()=>{for(const type of events)window.removeEventListener(type,block,true);window.removeEventListener('click',click,true);window.removeEventListener('keydown',key,true);banner.remove();delete window.__formLocalPicker};
 window.__formLocalPicker=state;
}"""


def pick_field(page, adapter, timeout=45, ready=None):
    guard = Engine(page, empty_profile(), adapter)
    installed = []
    try:
        guard.guard()
        for frame in page.frames:
            if frame == page.main_frame or adapter.accepts(frame.url):
                frame.evaluate(INSTALL)
                installed.append(frame)
        page.bring_to_front()
        if ready:
            ready()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            guard.guard()
            for frame in installed:
                if frame.is_detached() or (
                    frame != page.main_frame and not adapter.accepts(frame.url)
                ):
                    raise ValueError("The selected frame changed; inspect again")
                result = frame.evaluate(
                    "() => {const s=window.__formLocalPicker;return s?{result:s.result,cancel:s.cancel}:null}"
                )
                if result is None:
                    raise ValueError("The page changed during selection; inspect again")
                if result["cancel"]:
                    raise ValueError("Field selection cancelled")
                if result["result"]:
                    picked = result["result"]
                    if "error" in picked:
                        raise ValueError(picked["error"])
                    spec = picked["locator"]
                    if frame != page.main_frame:
                        spec["frame_url"] = frame.url
                    target = locate(page, spec, adapter.accepts)
                    if not target.evaluate("e=>e===window.__formLocalPicker.element"):
                        raise ValueError(
                            "The accessible locator does not uniquely identify the clicked field"
                        )
                    guard.guard()
                    return spec
            page.wait_for_timeout(100)
        raise ValueError("Field selection timed out. Choose on page again when ready.")
    finally:
        for frame in installed:
            try:
                frame.evaluate("() => window.__formLocalPicker?.cleanup()")
            except Exception:
                pass  # Navigation already removed the listeners.
