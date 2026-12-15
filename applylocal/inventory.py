"""Read-only DOM discovery; all mutations use accessible Playwright locators."""

from urllib.parse import urlparse


SCAN = r"""() => {
 const deep = (selector,root=document) => {
   let found=Array.from(root.querySelectorAll(selector));
   for(const e of root.querySelectorAll('*')) if(e.shadowRoot)found.push(...deep(selector,e.shadowRoot));
   return Array.from(new Set(found));
 };
 const text = e => (e?.innerText || e?.textContent || '').trim().replace(/\s+/g,' ');
 const ids = v => (v || '').split(/\s+/).filter(Boolean).map(id => text(document.getElementById(id))).join(' ');
 const name = e => e.getAttribute('aria-label') || ids(e.getAttribute('aria-labelledby')) ||
   Array.from(e.labels || []).map(text).join(' ') || e.getAttribute('title') || '';
 const visible = e => !!(e.getClientRects().length) && getComputedStyle(e).visibility !== 'hidden';
 const groups = deep('fieldset,[role="group"],[role="region"],[role="dialog"]');
 const scopeOf = e => {
   let g=e;
   while(g&&!g.matches('fieldset,[role="group"],[role="region"],[role="dialog"]'))g=g.parentElement||g.getRootNode()?.host;
   if (!g) return null;
   const role = g.getAttribute('role') || 'group';
   const label = name(g) || (g.tagName === 'FIELDSET' ? text(g.querySelector('legend')) : '');
   return label ? {role, name:label} : null;
 };
 const controls = deep('input,select,textarea,[role="combobox"],[role="textbox"],[role="checkbox"],[role="radio"],[role="menu"],[contenteditable="true"]');
 return {
  fields:controls.filter(e => e.type !== 'hidden' && e.type !== 'password').map(e => ({
   label:name(e), placeholder:e.getAttribute('placeholder') || '', tag:e.tagName.toLowerCase(),
   type:e.type || '', role:e.getAttribute('role') || '', scope:scopeOf(e), visible:visible(e),
   disabled:!!e.disabled || e.getAttribute('aria-disabled')==='true', read_only:!!e.readOnly,
   required:!!e.required || e.getAttribute('aria-required')==='true',
   value: e.type==='file' ? Array.from(e.files||[]).map(f=>f.name) :
    ['checkbox','radio'].includes(e.type) ? e.checked :
    e.getAttribute('role')==='checkbox' || e.getAttribute('role')==='radio' ? e.getAttribute('aria-checked') :
    (e.value ?? text(e)),
   min:e.min || '', max:e.max || '', step:e.step || '', pattern:e.pattern || '',
   max_length:e.maxLength ?? -1, multiple:!!e.multiple,
   help:ids(e.getAttribute('aria-describedby')),
   options:e.tagName==='SELECT' ? Array.from(e.options).map(o=>({label:o.label,value:o.value,disabled:o.disabled})) : [],
   locator: name(e) ? {by:'label',name:name(e)} : null
  })),
  buttons:deep('button,[role="button"],input[type="button"],input[type="submit"]')
   .filter(visible).map(e=>({name:name(e)||text(e)||e.value||'',type:e.type||'',scope:scopeOf(e)})),
  groups:groups.filter(visible).map(g=>({role:g.getAttribute('role')||'group',
    name:name(g)||(g.tagName==='FIELDSET'?text(g.querySelector('legend')):''),
    heading:text(g.querySelector('h1,h2,h3,h4'))})),
  headings:Array.from(document.querySelectorAll('h1,h2,h3,h4')).filter(visible).map(text)
 };
}"""


def inspect(page, accepts=None):
    accepts = accepts or (lambda url: urlparse(url).netloc == urlparse(page.url).netloc)
    result = {
        "url": page.url,
        "title": page.title(),
        "accessibility_tree": page.locator("body").aria_snapshot(),
        "frames": [],
    }
    for frame in page.frames:
        if frame == page.main_frame or accepts(frame.url):
            data = frame.evaluate(SCAN)
            data["url"] = frame.url
            data["name"] = frame.name
            result["frames"].append(data)
    return result


def locate(page, spec, accepts=None):
    accepts = accepts or (lambda url: urlparse(url).netloc == urlparse(page.url).netloc)
    root = page
    if spec.get("frame_url"):
        frames = [f for f in page.frames if f.url == spec["frame_url"] and accepts(f.url)]
        if len(frames) != 1:
            raise ValueError("Frame is missing or ambiguous")
        root = frames[0]
    scope = spec.get("scope")
    if scope:
        if "section_link" in scope:
            # Jobbnorge's CV containers lack ARIA names. Resolve the stable fragment
            # from the accessible in-page navigation link, never a generated CSS class.
            link = root.get_by_role("link", name=scope["section_link"], exact=True)
            if link.count() != 1:
                raise ValueError("CV navigation link is missing or ambiguous")
            fragment = urlparse(link.get_attribute("href") or "").fragment
            if not fragment or not all(c.isalnum() or c in "_-" for c in fragment):
                raise ValueError("CV navigation link has no safe section fragment")
            root = root.locator("id=" + fragment)
        else:
            root = root.get_by_role(scope["role"], name=scope["name"], exact=True)
        if root.count() != 1:
            raise ValueError("Scope is missing or ambiguous; use a unique accessible group")
    by = spec.get("by", "label")
    if by == "label":
        locator = root.get_by_label(spec["name"], exact=True)
    elif by == "role":
        locator = (
            root.get_by_role(spec["role"], name=spec["name"], exact=True)
            if "name" in spec
            else root.get_by_role(spec["role"])
        )
    else:
        raise ValueError("Only label and role locators are supported")
    # Hidden duplicates are common in Angular forms. Never choose a visible index.
    locator = locator.filter(visible=True)
    if locator.count() != 1:
        raise ValueError(
            "Field is missing or ambiguous; inspect again and provide a semantic scope"
        )
    return locator
