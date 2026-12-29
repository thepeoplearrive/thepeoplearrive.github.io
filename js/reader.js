/* All notes live only in the open document. There are no network writes. */
(() => {
  'use strict';
  const all=(q,node=document)=>Array.from(node.querySelectorAll(q));
  const el=(id)=>document.getElementById(id);
  // Let ordinary anchors work even when JavaScript is unavailable.
  const view=document.querySelector('.view');
  const picker=view.querySelector('.choose');
  let settled=0;
  function show(focus){
    const id=location.hash.slice(1);
    const target=el(id);
    if(!picker || (focus && id && !target?.matches('.scene')))return;
    const scene=target?.matches('.scene') ? target : null;
    const key=scene?.dataset.key || 'crate';
    for(const node of all('.scene'))node.hidden=node.dataset.key!==key;
    for(const a of all('a[data-scene]')){
      if(a.dataset.scene===key)a.setAttribute('aria-current','true');
      else a.removeAttribute('aria-current');
    }
    if(!scene)return;
    if(!focus) {
      // The browser makes its own jump to the scene, sometimes after this script has
      // finished. Give the scene a margin so that jump also stops at the right place.
      const top=scene.getBoundingClientRect().top;
      const lead=view.id==='book-club' ? top+window.scrollY
        : top-picker.getBoundingClientRect().top+(parseFloat(getComputedStyle(picker).scrollMarginTop)||0);
      scene.style.scrollMarginTop=`${lead}px`;
      // First arrival: bring the scene choices into view and leave focus alone.
      if(view.id==='book-club')window.scrollTo(0,0);
      else picker.scrollIntoView({block:'start'});
      settled=window.scrollY;
      return;
    }
    // A reader switched scenes: put focus on the scene that is now selected.
    const tabs=picker.querySelector('.choices').getBoundingClientRect();
    picker.querySelector('a[aria-current]').focus({preventScroll:true});
    if(tabs.top<0 || tabs.bottom>innerHeight)picker.scrollIntoView({block:'start'});
  }
  const sizes=document.querySelector('button.size');
  sizes?.addEventListener('click',()=>{
    const large=document.getElementById('start-reading').classList.toggle('large-type');
    sizes.setAttribute('aria-pressed',String(large));
  });
  const fields=all('textarea');
  function sync(field){
    const area=field.closest('.writing');
    area.querySelector('.hand').textContent=field.value;
    if(field.id==='note-sign') {
      const text=field.value.trim().replace(/\s+/g,' ');
      el('line-on-door').textContent=text;
      el('line-on-door').closest('.writable').classList.toggle('filled',Boolean(text));
      all('.jump-sign').forEach(b=>b.hidden=!text);
    }
  }
  fields.forEach(field=>{
    field.addEventListener('input',()=>sync(field));
    const area=field.closest('.writing');
    area.querySelector('[data-clear]').addEventListener('click',()=>{
      field.value='';sync(field);field.focus();
    });
    area.querySelector('[data-print]').addEventListener('click',()=>{sync(field);window.print()});
  });
  const showSign=document.querySelector('[data-show]');
  if(showSign) {
    const edit=document.querySelector('[data-edit]');
    showSign.addEventListener('click',()=>{
      edit.focus({preventScroll:true});
      edit.closest('.guide-pic').scrollIntoView({block:'start'});
    });
    edit.addEventListener('click',()=>el('note-sign').focus());
  }
  function reset(){fields.forEach(field=>{field.value='';sync(field)})}
  window.addEventListener('pagehide',reset);
  // pageshow also fires after the first load. Clear only a page restored by Back.
  window.addEventListener('pageshow',event=>{if(event.persisted)reset()});
  window.addEventListener('hashchange',()=>show(true));
  all('a[href^="#"]').forEach(a=>a.addEventListener('click',e=>{
    if(e.defaultPrevented||e.button!==0||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;
    if(a.hash==='#main'){
      e.preventDefault();el('main').focus({preventScroll:true});el('main').scrollIntoView();return;
    }
    if(a.hash===location.hash && el(a.hash.slice(1))?.matches('.scene')) {e.preventDefault();show(true)}
  }));
  // Pick up anything typed before this script arrived.
  fields.forEach(sync);
  document.documentElement.classList.add('js');
  show(false);
  // The browser resolves a deep link again when loading ends. Correct that jump only
  // if the reader has not started using the page: images can take many seconds.
  if(/^#(read|guide)-(crate|sign)$/.test(location.hash)){
    let used=false;
    const arrivals=['pointerdown','touchstart','wheel','keydown','input'];
    const mark=()=>{used=true};
    arrivals.forEach(type=>window.addEventListener(type,mark,{passive:true}));
    window.addEventListener('load',()=>requestAnimationFrame(()=>{
      arrivals.forEach(type=>window.removeEventListener(type,mark));
      const target=el(location.hash.slice(1));
      const margin=target ? parseFloat(getComputedStyle(target).scrollMarginTop)||0 : 0;
      const atTarget=target && Math.abs(target.getBoundingClientRect().top-margin)<2;
      if(!used && (atTarget || Math.abs(window.scrollY-settled)<2))show(false);
    }),{once:true});
  }
})();
